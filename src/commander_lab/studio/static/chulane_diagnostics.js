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
      // No exact scope (unsent edits, conflict, stale base, commander
      // missing or no saved revision): show no figures at all instead of
      // silently falling back to an older draft or the saved revision.
      const section = h("section", { class: "section", id: "chulane-diagnostics" },
        h("h3", {}, copy("Chulane diagnostics (exact list)", "Chulane-Diagnostik (exakte Liste)")),
        h("p", { class: "bad" }, copy(
          "Diagnostics unavailable: the working list is not saved exactly "
          + "(unsent edits, a draft conflict, a stale base, a missing commander "
          + "or no saved revision). No figures are shown for an unverified scope.",
          "Diagnostik nicht verfügbar: Die Arbeitsliste ist nicht exakt gespeichert "
          + "(ungesendete Änderungen, Entwurfskonflikt, veraltete Basis, fehlender "
          + "Commander oder kein gespeicherter Stand). Für einen ungeprüften Stand "
          + "werden keine Zahlen gezeigt.")));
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
      const countText = (row) => (row.positive_copies === null || row.positive_copies === undefined
        ? `${unknown} (${copy("known positives", "bekannte Positive")} `
          + `${value(row.assessed_positive_copies)}, ${copy("assessed", "geprüft")} `
          + `${value(row.assessed_copies)} / ${value(row.total_copies)})`
        : `${value(row.positive_copies)} / ${value(row.total_copies)}`);
      const engineRows = (payload.engine || []).map((row) => details(
        `${german ? row.label_de : row.label_en}: ${countText(row)}`,
        h("p", { class: "muted" }, german ? row.timing_de : row.timing_en),
        h("p", { class: "muted" }, german ? row.not_de : row.not_en),
        h("ul", {}, (row.cards || []).map((card) =>
          h("li", {}, `${card.name} ×${card.quantity} — ${card.matched_phrase}`)))));
      const protectionRows = (payload.protection || []).map((cell) => details(
        `${cell.effect} · ${german ? cell.object_de : cell.object_en} · ${cell.timing}: `
        + `${countText(cell)}`,
        h("p", { class: "muted" }, german ? cell.covers_de : cell.covers_en),
        h("p", { class: "muted" }, german ? cell.not_de : cell.not_en),
        h("ul", {}, (cell.cards || []).map((card) =>
          h("li", {}, `${card.name} ×${card.quantity} — ${card.matched_phrase}`)))));
      const landDrops = (mana.land_drops || []).map((cell) =>
        `${copy("turn", "Zug")} ${cell.turn} (${cell.draws}): ${pct(cell.p_at_least)}`).join(" · ");
      const requirements = (mana.colour_requirements || []).map((entry) =>
        h("p", {}, `${entry.requirement}: ` + (entry.turns || []).map((cell) =>
          `T${cell.turn} ${pct(cell.p_colours_given_lands)}`).join(" · ")));
      const tax = ((mana.commander_tax || {}).facts || []).map((fact) => fact.cost).join(" → ");
      root.replaceChildren(
        h("h3", {}, copy("Chulane diagnostics (exact list)", "Chulane-Diagnostik (exakte Liste)")),
        h("p", {}, `${copy("Commander", "Commander")}: ${value(coverage.commander)}`),
        h("p", {}, `${copy("Coverage", "Abdeckung")}: ${value(coverage.resolved_copies)}`
          + ` / ${value(coverage.total_copies)}`
          + (coverage.complete ? "" : ` — ${copy("incomplete, dependent totals unknown",
            "unvollständig, abhängige Summen unbekannt")}`)),
        h("p", { class: "muted" }, `deck_hash ${value(payload.deck_hash)}`),
        details(copy("Mana (exact, lands only)", "Mana (exakt, nur Länder)"),
          h("p", {}, `${copy("Lands", "Länder")}: ${value(mana.lands)} · `
            + `${copy("nonland", "Nichtland")}: ${value(mana.nonland)}`),
          h("p", {}, landDrops),
          ...(mana.colour_complete === false ? [h("p", { class: "muted" }, copy(
            "Colour figures unknown: a land's colours are unknown, reachable only "
            + "by search, or on a modal back face (never a direct-only exact figure).",
            "Farbwerte unbekannt: Landfarben sind unbekannt, nur per Suche "
            + "erreichbar oder auf einer modalen Rückseite (nie ein nur-direkter "
            + "Exaktwert)."))] : []),
          ...requirements,
          h("p", { class: "muted" }, `${copy("Commander tax", "Commander-Steuer")}: ${tax}`),
          h("p", { class: "muted" }, german ? mana.method_de : mana.method_en)),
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

  return { mount, sameScope };
})();
