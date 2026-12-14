"use strict";

// Chulane whole-deck diagnostics (Refs #2310): one exact revision or stamped
// draft, coverage first, unknown is null and shown as unknown, never 0.
// Descriptive only: no score, no rating, no automatic change. Mounted in the
// Overview tab; stale answers are dropped by epoch and full scope echo.
const StudioChulaneDiagnostics = (() => {
  let epoch = 0;

  function sameScope(a, b) {
    if (!a || !b) return false;
    return ["kind", "deck_id", "branch", "revision_id", "draft_stamp", "expected_hash"]
      .every((key) => (a[key] ?? null) === (b[key] ?? null));
  }

  function renderUnavailable(section, h, german) {
    const copy = (en, de) => (german ? de : en);
    section.replaceChildren(
      h("h3", {}, copy("Chulane diagnostics (exact list)", "Chulane-Diagnostik (exakte Liste)")),
      h("p", { class: "bad" }, copy(
        "Diagnostics unavailable: the full working list does not match a confirmed saved state. "
        + "No figures are shown.",
        "Diagnostik nicht verfügbar: Die vollständige Arbeitsliste stimmt mit keinem bestätigten "
        + "Speicherstand überein. Es werden keine Zahlen gezeigt.")));
  }
  function invalidate(section, { h, german }) {
    ++epoch;
    renderUnavailable(section, h, german);
  }

  function mount(container, deps) {
    const { h, api, scope, german, isCurrent } = deps;
    const copy = (en, de) => (german ? de : en);
    const unknown = copy("unknown", "unbekannt");
    const value = (entry) => (entry === null || entry === undefined ? unknown : String(entry));
    const pct = (entry) => (entry === null || entry === undefined
      ? unknown : `${typeof StudioUI !== "undefined" ? StudioUI.num(100 * entry, 1) : 100 * entry} %`);
    const requested = scope();
    const myEpoch = ++epoch;
    if (!requested) {
      const section = h("section", { class: "section", id: "chulane-diagnostics" });
      renderUnavailable(section, h, german);
      container.append(section);
      return;
    }
    const section = h("section", { class: "section", id: "chulane-diagnostics" },
      h("h3", {}, copy("Chulane diagnostics (exact list)", "Chulane-Diagnostik (exakte Liste)")),
      h("p", { class: "muted" }, copy("Loading diagnostics …", "Diagnostik wird geladen …")));
    container.append(section);
    const stillCurrent = () => myEpoch === epoch && isCurrent() && sameScope(scope(), requested);
    api("/api/chulane-diagnostics", "POST", requested).then((payload) => {
      if (!stillCurrent()) return;
      if (!sameScope(payload.scope, requested)) return; // stale or foreign echo
      render(section, payload);
    }).catch(() => {
      if (!stillCurrent()) return;
      section.replaceChildren(
        h("h3", {}, copy("Chulane diagnostics (exact list)", "Chulane-Diagnostik (exakte Liste)")),
        h("p", { class: "bad" }, copy(
          "Diagnostics unavailable for this exact list (stale or unknown scope). Reload the variant.",
          "Diagnostik für diese exakte Liste nicht verfügbar (veralteter oder unbekannter Stand). Variante neu laden.")),
        h("p", { class: "muted" }, copy("No figures are shown for an unverified scope.",
          "Für einen ungeprüften Stand werden keine Zahlen gezeigt.")));
    });

    function details(title, ...children) {
      return h("details", {}, h("summary", {}, title), ...children);
    }

    function manualRamp(data) {
      const title = copy("Compare land-search creatures", "Landsuchende Kreaturen vergleichen");
      if (!data?.sources?.length || !data.options?.length) {
        return details(title, h("p", {}, copy(
          "No verified pair for this list and collection. Coverage is partial.",
          "Kein belegtes Paar für diese Liste und Sammlung. Abdeckung unvollständig.")));
      }
      function picker(id, cards) {
        const description = h("p", { role: "status" });
        const select = h("select", { id, onchange: () => {
          const card = cards.find((item) => item.card_id === select.value);
          description.textContent = !card ? "" : `${card.name} · ${value(card.mana_cost)} · `
            + copy("available (minimum): ", "verfügbar (mindestens): ")
            + value(card.available_lower_bound) + " · " + card.oracle_text;
        } }, h("option", { value: "" }, copy("Choose a creature …", "Kreatur wählen …")),
        cards.map((card) => h("option", { value: card.card_id }, card.name)));
        return h("div", {}, h("label", {}, id === "ramp-open" ? copy("In the list", "In der Liste")
          : copy("Available collection", "Verfügbare Sammlung"), select), description);
      }
      return details(title, h("p", { class: "muted" }, copy(
        "Same function: search for lands and put them onto the battlefield. Check activation costs, timing and conditions. Limited to verified single-face creatures in this snapshot. No deck changes.",
        "Gleiche Funktion: Länder suchen und ins Spiel bringen. Aktivierungskosten, Zeitpunkt und Bedingungen beachten. Nur bestätigte einseitige Kreaturen dieses Stands. Keine Deckänderung.")),
        picker("ramp-open", data.sources), picker("ramp-available", data.options));
    }

    function render(root, payload) {
      const coverage = payload.coverage || {};
      const mana = payload.mana || {};
      const exportButton = h("button", {
        type: "button", class: "small",
        onclick: () => {
          const blob = new Blob([JSON.stringify(payload, null, 2)],
            { type: "application/json" });
          const link = document.createElement("a");
          link.href = URL.createObjectURL(blob);
          link.download = "chulane-diagnostics.json";
          link.click();
          URL.revokeObjectURL(link.href);
        },
      }, copy("Export diagnostics JSON (private)", "Diagnostik-JSON exportieren (privat)"));
      const engineRows = (payload.engine || []).map((row) => details(
        `${german ? row.label_de : row.label_en}: ${value(row.positive_copies)} / ${value(row.total_copies)}`
        + ` (${copy("assessed", "geprüft")} ${value(row.assessed_copies)})`,
        h("p", { class: "muted" }, german ? row.timing_de : row.timing_en),
        h("p", { class: "muted" }, german ? row.not_de : row.not_en),
        h("ul", {}, (row.cards || []).map((card) =>
          h("li", {}, `${card.name} ×${card.quantity} — ${card.matched_phrase}`)))));
      const protectionRows = (payload.protection || []).map((cell) => details(
        `${cell.effect} · ${german ? cell.object_de : cell.object_en} · ${cell.timing}: `
        + `${value(cell.positive_copies)} / ${value(cell.total_copies)}`,
        h("p", { class: "muted" }, german ? cell.covers_de : cell.covers_en),
        h("p", { class: "muted" }, german ? cell.not_de : cell.not_en),
        h("ul", {}, (cell.cards || []).map((card) =>
          h("li", {}, `${card.name} ×${card.quantity} — ${card.matched_phrase}`)))));
      const landDrops = (mana.land_drops || []).map((cell) =>
        `${copy("turn", "Zug")} ${cell.turn} (${cell.draws}): ${pct(cell.p_at_least)}`).join(" · ");
      const colours = mana.colour_requirements || [];
      const turns = colours.flatMap((entry) => entry.turns || []);
      const noColours = turns.length > 0 && turns.every((cell) => cell.p_colours_given_lands == null);
      const colourContext = () => {
        if (coverage.complete !== true) return copy(
          "Exact colour chances unknown: not all copies could be resolved.",
          "Exakte Farbchancen unbekannt: Nicht alle Kopien konnten zugeordnet werden.");
        if (mana.unknown_type > 0) return copy(
          "Exact colour chances unknown. Copies without a known type: ",
          "Exakte Farbchancen unbekannt. Kopien ohne bekannten Typ: ") + value(mana.unknown_type);
        const facts = [
          [copy("Search lands", "Suchländer"), mana.lands_search],
          [copy("Unresolved searches", "Ungeklärte Landsuchen"), mana.lands_search_unknown],
          [copy("Lands without colour data", "Länder ohne Farbdaten"), mana.lands_unknown_colours],
          [copy("Modal land backs", "Modale Land-Rückseiten"), mana.modal_land_backs],
        ].filter(([, count]) => Number.isSafeInteger(count) && count > 0);
        const explanation = mana.lands === 0 ? copy(
          "Exact colour chances unknown: with no land fronts, no hand meets the minimum land count.",
          "Exakte Farbchancen unbekannt: Ohne Land-Vorderseiten erfüllt keine Hand die Mindestzahl an Ländern.")
          : copy("Exact colour chances unknown: no conditional result for this list.",
          "Exakte Farbchancen unbekannt: Für diese Liste liegt kein Ergebnis unter der Mindestland-Bedingung vor.");
        return explanation + (facts.length ? " " + facts.map(([label, count]) => `${label}: ${count}`).join(" · ") : "");
      };
      const requirements = noColours ? [h("p", { class: "note" }, colourContext())] : colours.map((entry) =>
        h("p", {}, `${entry.requirement}: ` + (entry.turns || []).map((cell) =>
          `T${cell.turn} ${pct(cell.p_colours_given_lands)}`).join(" · ")));
      const tax = ((mana.commander_tax || {}).facts || []).map((fact) => fact.cost).join(" → ");
      root.replaceChildren(
        h("h3", {}, copy("Chulane diagnostics (exact list)", "Chulane-Diagnostik (exakte Liste)")),
        h("p", {}, `${copy("Coverage", "Abdeckung")}: ${value(coverage.resolved_copies)}`
          + ` / ${value(coverage.total_copies)}`
          + (coverage.complete ? "" : ` — ${copy("incomplete, dependent totals unknown",
            "unvollständig, abhängige Summen unbekannt")}`)),
        h("p", { class: "muted" }, `deck_hash ${value(payload.deck_hash)}`),
        details(copy("Mana (exact, lands only)", "Mana (exakt, nur Länder)"),
          h("p", {}, `${copy("Lands", "Länder")}: ${value(mana.lands)} · `
            + `${copy("nonland", "Nichtland")}: ${value(mana.nonland)}`),
          h("p", {}, landDrops),
          ...requirements,
          h("p", { class: "muted" }, `${copy("Commander tax", "Commander-Steuer")}: ${tax}`),
          h("p", { class: "muted" }, german ? mana.method_de : mana.method_en)),
        manualRamp(payload.ramp_options),
        details(copy("Engine dependencies", "Engine-Abhängigkeiten"), ...engineRows),
        details(copy("Protection (effect × object × timing)",
          "Schutz (Effekt × Objekt × Timing)"), ...protectionRows),
        details(copy("Recovery scenarios", "Erholungs-Szenarien"),
          (payload.recovery || []).map((entry) => h("p", {},
            `${german ? entry.label_de : entry.label_en}: `
            + `${german ? entry.prerequisites_de : entry.prerequisites_en}`))),
        details(copy("Table sizes 6/7/8", "Tischgrößen 6/7/8"),
          (payload.table_sizes || []).map((entry) => h("p", {},
            german ? entry.note_de : entry.note_en))),
        details(copy("Finite finishers (manual examples)",
          "Endliche Finisher (manuelle Beispiele)"),
          (payload.finite_finishers || []).map((entry) => h("p", {},
            `${german ? entry.example_de : entry.example_en} — `
            + `${german ? entry.prerequisites_de : entry.prerequisites_en}`))),
        details(copy("Hints (roles/text-fit, never positive)",
          "Hinweise (Rollen/Textfit, nie positiv)"),
          h("p", { class: "muted" }, german ? payload.hints_note_de : payload.hints_note_en),
          h("ul", {}, (payload.hints || []).slice(0, 80).map((hint) =>
            h("li", {}, `${hint.name} ×${hint.quantity} — ${hint.source}: ${hint.hint}`)))),
        h("p", { class: "muted" }, german ? payload.method_de : payload.method_en),
        exportButton);
    }
  }

  return { mount, sameScope, invalidate };
})();
