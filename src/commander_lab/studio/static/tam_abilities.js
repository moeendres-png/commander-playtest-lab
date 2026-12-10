"use strict";
// BUILD-only public Oracle search; private evidence is separately scoped and requested on demand.
const StudioTamAbilities = (() => {
  const TAM = "Tam, the Possibility";
  const OPEN_ID = "tam-ability-finder-open";
  const DISCOVERY_ID = "tam-discovery-open";
  const copy = (en, de) => typeof StudioLocale === "undefined" ? en : StudioLocale.text(en, de);
  let active = null;

  function eligible(commander, deckCommanders) {
    return commander === TAM && Array.isArray(deckCommanders) &&
      deckCommanders.length === 1 && deckCommanders[0] === TAM;
  }

  function closed() {
    const previous = active;
    active = null;
    if (!previous?.panel.isConnected) return;
    (previous.trigger.isConnected ? previous.trigger
      : document.getElementById(previous.trigger.id || OPEN_ID))?.focus();
  }

  // The shared modal may have closed or been replaced, or the open deck may
  // have lost its sole Tam commander. A revoked finder never regains authority.
  function recheckScope(session = active) {
    if (!session || active !== session) return false;
    if (!session.panel.isConnected || session.modal.hidden) {
      active = null;
      return false;
    }
    if (session.canOpen()) {
      session.discovery?.recheck();
      session.shortlist?.recheck();
      session.updateVariantLabel();
      return true;
    }
    const hadFocus = session.panel.contains(document.activeElement);
    active = null; // skip normal close's restoration to the now-ineligible launcher
    session.closeModal();
    if (hadFocus) session.focusAfterRevocation();
    return false;
  }

  function control({
    h, api, modal, box, closeModal, canOpen = () => true,
    evidenceScope, shortlistScope, addToDraft, focusAfterRevocation = () => {},
  }) {
    const options = {h, api, modal, box, closeModal, canOpen, evidenceScope, shortlistScope, addToDraft, focusAfterRevocation};
    const discovery = shortlistScope && typeof StudioTamDiscovery !== "undefined";
    const launch = (id, label, initialView) => h("button", {
      type: "button", class: "small", id, "aria-haspopup": "dialog",
      onclick: event => { if (canOpen()) open(options, event.currentTarget, initialView); },
    }, label);
    return h("div", {class: "actions"},
      launch(OPEN_ID, copy("Find Planeswalker abilities", "Planeswalker-Fähigkeiten finden"), "abilities"),
      discovery ? launch(DISCOVERY_ID, copy("Discover cards for Tam", "Karten für Tam entdecken"), "discovery") : null);
  }

  function inclusionLine(row) {
    const source = row.source === "local_tam_decklists"
      ? copy("Local Tam decklists", "Lokale Tam-Decklisten")
      : copy("Imported EDHREC view", "Importierte EDHREC-Ansicht");
    const count = row.status === "recorded" ? `${row.n}/${row.total}`
      : row.status === "lower_bound" ? copy(`At least ${row.n}/${row.total}`, `Mindestens ${row.n}/${row.total}`)
        : copy("Inclusion unknown", "Inklusion unbekannt");
    const coverage = row.covered_decks === null || row.covered_decks === row.total ? ""
      : " · " + copy(`${row.covered_decks}/${row.total} lists fully identified`,
        `${row.covered_decks}/${row.total} Listen vollständig identifiziert`);
    const ref = typeof row.snapshot_ref === "string" && /^[0-9a-f]{16}$/.test(row.snapshot_ref)
      ? copy(`Snapshot reference ${row.snapshot_ref}`, `Snapshot-Referenz ${row.snapshot_ref}`)
      : copy("Snapshot reference unavailable", "Snapshot-Referenz nicht verfügbar");
    return `${row.cohort} · ${count} · ${source} · ${row.snapshot_date || copy("date unknown", "Datum unbekannt")} · ${ref}${coverage}`;
  }

  function cardEvidence({h, api, evidenceScope}, row, id, live) {
    if (!evidenceScope || typeof row.oracle_id !== "string") return null;
    const status = h("p", {role: "status", "aria-live": "polite"});
    const body = h("div", {id, hidden: true}, status);
    let intent = 0;
    const toggle = h("button", {
      type: "button", class: "small", "aria-controls": id, "aria-expanded": "false",
      onclick: async () => {
        if (!live()) return;
        const request = ++intent;
        if (!body.hidden) {
          body.hidden = true;
          toggle.setAttribute("aria-expanded", "false");
          return;
        }
        body.hidden = false;
        toggle.setAttribute("aria-expanded", "true");
        body.replaceChildren(status);
        const unknown = () => { status.textContent = copy(
          "Ownership and inclusion are unknown for the current variant. Try again after it loads.",
          "Besitz und Inklusion sind für die aktuelle Variante unbekannt. Nach dem Laden erneut versuchen."
        ); };
        const scope = evidenceScope();
        if (!scope) { unknown(); return; }
        const {epoch, ...branch} = scope;
        const current = () => request === intent && body.isConnected && live() &&
          JSON.stringify(evidenceScope()) === JSON.stringify({...branch, epoch});
        status.textContent = copy("Loading local evidence…", "Lokale Belege werden geladen…");
        try {
          const params = new URLSearchParams({...branch, oracle_id: row.oracle_id});
          const answer = await api("/api/tam/planeswalker-evidence?" + params);
          if (!live() || request !== intent || !body.isConnected) return;
          if (!current() || answer.oracle_id !== row.oracle_id) { unknown(); return; }
          const ownership = {owned: copy("Owned", "Im Besitz"),
            not_owned: copy("Not owned (explicitly recorded)", "Nicht im Besitz (ausdrücklich erfasst)"),
            unknown: copy("Ownership unknown", "Besitz unbekannt")}[answer.ownership];
          status.textContent = `${ownership} · ${copy("Local inventory", "Lokale Sammlung")}`;
          body.append(answer.inclusion.length ? h("ul", {"aria-label": copy("Inclusion evidence", "Inklusionsbelege")},
            ...answer.inclusion.map(item => h("li", {}, inclusionLine(item)))) :
            h("p", {class: "note"}, copy("No inclusion evidence recorded for this identity.", "Keine Inklusionsbelege für diese Kartenidentität erfasst.")));
          if (answer.limited) body.append(h("p", {class: "note"}, copy("Only part of the evidence was available.", "Nur ein Teil der Belege war verfügbar.")));
        } catch (_error) {
          if (live() && request === intent && body.isConnected) unknown();
        }
      },
    }, copy("Card evidence", "Kartenbelege"));
    return h("div", {}, toggle, body);
  }

  function open({h, api, modal, box, closeModal, canOpen, evidenceScope, shortlistScope, addToDraft, focusAfterRevocation}, trigger, initialView) {
    const title = h("h2", {id: "tam-ability-title"},
      copy("Find Planeswalker abilities", "Planeswalker-Fähigkeiten finden"));
    const close = h("button", {type: "button", onclick: closeModal}, copy("Close", "Schließen"));
    const phrase = h("input", {id: "tam-ability-query", type: "search", maxLength: 120,
      placeholder: copy("e.g. draw a card", "z. B. draw a card")});
    const prefix = h("select", {id: "tam-ability-prefix"},
      h("option", {value: ""}, copy("Any prefix", "Alle Präfixe")),
      h("option", {value: "plus"}, "+"),
      h("option", {value: "minus"}, "\u2212 / -"),
      h("option", {value: "zero"}, "0"));
    const search = h("button", {type: "submit", class: "small"}, copy("Search", "Suchen"));
    const status = h("p", {role: "status", "aria-live": "polite", "aria-atomic": "true", tabIndex: -1});
    const coverage = h("p", {class: "note"});
    const results = h("ul", {"aria-label": copy("Matching abilities", "Passende Fähigkeiten")});
    const prev = h("button", {type: "button", class: "small", disabled: true},
      copy("Previous", "Zurück"));
    const next = h("button", {type: "button", class: "small", disabled: true},
      copy("Next", "Weiter"));
    const form = h("form", {class: "actions"},
      h("label", {for: "tam-ability-query"}, copy("Face name or Oracle text", "Seitenname oder Oracle-Text")),
      phrase, h("label", {for: "tam-ability-prefix"}, copy("Printed loyalty prefix", "Gedrucktes Loyalitätspräfix")),
      prefix, search);
    const draftStatus = addToDraft ? h("p", {role: "status", "aria-live": "polite", "aria-atomic": "true"}) : null;
    const shortlist = shortlistScope && typeof StudioTamShortlist !== "undefined" ? StudioTamShortlist.panel({
      h, api, copy, scope: shortlistScope, live: () => finderLive(), addToDraft,
      draftAdded: name => {
        if (!finderLive()) return;
        draftStatus.textContent = copy(`${name} added to this draft. No revision saved.`,
          `${name} zum Entwurf hinzugefügt. Kein Stand gespeichert.`);
        updateVariantLabel();
        if (activeView === "discovery") discovery?.refresh();
      },
    }) : null;
    let activeView = initialView;
    const finderLive = () => active === session && session.panel.isConnected && !session.modal.hidden;
    const discovery = shortlist && typeof StudioTamDiscovery !== "undefined" ? StudioTamDiscovery.mount({
      h, api, scope: shortlistScope,
      live: () => finderLive() && activeView === "discovery",
      selectionChanged: () => shortlist.recheck(),
      cardActions: shortlist.cardAction,
    }) : null;
    const abilities = h("section", {},
      h("p", {class: "note"}, copy(
        "From the local Scryfall Oracle catalog, not a complete list or a playability check. Search uses the recorded Oracle text.",
        "Aus dem lokalen Scryfall-Oracle-Katalog, keine vollständige Liste oder Spielbarkeitsprüfung. Die Suche nutzt den gespeicherten Oracle-Text."
      )),
      form, status, coverage, h("div", {class: "actions"}, prev, next), results);
    const tabs = discovery ? h("div", {class: "actions", role: "tablist",
      "aria-label": copy("Tam Finder views", "Ansichten der Tam-Suche")}) : null;
    const tabButtons = [];
    if (discovery) {
      for (const [view, body, text] of [
        ["abilities", abilities, copy("Ability search", "Fähigkeitssuche")],
        ["discovery", discovery.panel, copy("Card discovery", "Kartensuche")],
      ]) {
        const tab = h("button", {type: "button", class: "small", role: "tab",
          id: "tam-view-" + view, "aria-controls": "tam-panel-" + view,
          onclick: () => selectView(view)}, text);
        body.id = "tam-panel-" + view;
        body.setAttribute("role", "tabpanel");
        body.setAttribute("aria-labelledby", tab.id);
        tabButtons.push(tab);
        tabs.append(tab);
      }
      tabs.addEventListener("keydown", event => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const index = event.key === "Home" ? 0 : event.key === "End" ? 1 :
          (tabButtons.indexOf(document.activeElement) + 1) % tabButtons.length;
        tabButtons.forEach((tab, position) => { tab.tabIndex = position === index ? 0 : -1; });
        tabButtons[index].focus();
      });
    }
    const variantLabel = h("p", {class: "tam-variant muted", hidden: true});
    const abilityShortlistSlot = h("div", {class: "tam-shortlist-slot"}, shortlist?.section);
    const panel = h("section", {class: "tam-finder-shell", role: "dialog", "aria-modal": "true", "aria-labelledby": title.id},
      h("header", {class: "tam-finder-head"},
        h("div", {}, title, variantLabel), h("div", {class: "tam-finder-actions"}, shortlist?.opener, close)),
      tabs, draftStatus, abilityShortlistSlot, abilities, discovery?.panel);
    box.className = discovery ? "plain tam-finder-box" : "plain";
    box.replaceChildren(panel);
    modal.hidden = false;
    function updateVariantLabel() {
      const current = shortlistScope?.();
      variantLabel.hidden = !current;
      variantLabel.textContent = current ? copy(
        `Variant: ${current.branch}${current.draft_stamp ? " · Editing a draft" : ""}`,
        `Variante: ${current.branch}${current.draft_stamp ? " · Entwurf in Bearbeitung" : ""}`) : "";
    }
    const session = {panel, trigger, modal, closeModal, canOpen, focusAfterRevocation,
      shortlist, discovery, updateVariantLabel};
    active = session;

    function selectView(view, focusContent = false) {
      if (!recheckScope(session)) return;
      if (activeView !== view) shortlist?.close();
      activeView = view;
      title.textContent = view === "discovery" ? copy("Tam card picker", "Tams Kartenauswahl")
        : copy("Find Planeswalker abilities", "Planeswalker-Fähigkeiten finden");
      if (discovery) {
        const slot = view === "discovery" ? discovery.shortlistSlot : abilityShortlistSlot;
        if (shortlist.section.parentElement !== slot) slot.append(shortlist.section);
        abilities.hidden = view !== "abilities";
        discovery.panel.hidden = view !== "discovery";
        tabButtons.forEach((tab, index) => {
          const selected = index === (view === "abilities" ? 0 : 1);
          tab.setAttribute("aria-selected", String(selected));
          tab.tabIndex = selected ? 0 : -1;
        });
      }
      if (view === "discovery" && discovery) discovery.open({focus: focusContent});
      else {
        if (focusContent) phrase.focus();
        load(0);
      }
    }

    // Focus stays in this dialog; the shared BUILD modal still closes on Escape or backdrop.
    panel.addEventListener("keydown", event => {
      if (event.key !== "Tab") return;
      const controls = Array.from(panel.querySelectorAll(discovery
        ? "input, select, button:not([disabled]), a[href], summary"
        : "input, select, button:not([disabled])"
      )).filter(control => {
        if (control.closest?.("[hidden]") || control.getAttribute?.("tabindex") === "-1" ||
            (control.getClientRects && control.getClientRects().length === 0)) return false;
        // A collapsed details element can still lay out its undisclosed children.
        const collapsed = control.closest?.("details:not([open])");
        return !collapsed || collapsed.querySelector("summary")?.contains(control);
      });
      const first = controls[0], last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first.focus();
      }
    });

    let sequence = 0, previousOffset = null, nextOffset = null;
    let filters = {q: "", prefix: ""};
    function updatePager() {
      // Disabling a focused control can synchronously blur it back to the body.
      const focused = document.activeElement;
      prev.disabled = previousOffset === null;
      next.disabled = nextOffset === null;
      const disabledFocusedPager = (focused === prev && prev.disabled) || (focused === next && next.disabled);
      if (disabledFocusedPager && (document.activeElement === focused || document.activeElement === document.body)) {
        // With no enabled pager after the status, its next Tab could leave the dialog.
        const fallback = prev.disabled && next.disabled ? phrase : status;
        fallback.focus();
      }
    }
    async function load(page) {
      if (activeView !== "abilities" || !recheckScope(session)) return;
      const current = ++sequence;
      const live = () => current === sequence && activeView === "abilities" && recheckScope(session);
      const params = new URLSearchParams({commander: TAM, ...filters, offset: String(page)});
      status.textContent = copy("Loading local ability lines…", "Lokale Fähigkeitszeilen werden geladen…");
      coverage.textContent = "";
      results.replaceChildren();
      try {
        const answer = await api("/api/tam/planeswalker-abilities?" + params);
        if (!live()) return;
        previousOffset = answer.previous_offset;
        nextOffset = answer.next_offset;
        const c = answer.coverage;
        if (c) {
          coverage.textContent = copy(
            `Of ${c.candidate_cards} local Planeswalker card records, ${c.excluded_legality} excluded by stored legality and ${c.omitted_facts} omitted for missing or ambiguous facts.`,
            `Von ${c.candidate_cards} lokalen Planeswalker-Karteneinträgen: ${c.excluded_legality} wegen gespeicherter Legalität ausgeschlossen und ${c.omitted_facts} wegen fehlender oder mehrdeutiger Fakten ausgelassen.`
          ) + (c.scan_limited ? " " + copy("Only part of the local catalog was scanned.", "Nur ein Teil des lokalen Katalogs wurde geprüft.") : "");
        }
        if (answer.status !== "available") {
          status.textContent = copy("No usable local Planeswalker facts are available.", "Keine nutzbaren lokalen Planeswalker-Fakten verfügbar.");
        } else if (!answer.match_count) {
          status.textContent = copy(
            `No matches in ${c.indexed_lines} indexed ability lines.`,
            `Keine Treffer in ${c.indexed_lines} erfassten Fähigkeitszeilen.`
          );
        } else if (!answer.rows.length) {
          status.textContent = copy(
            `No matches on this page. ${answer.match_count} matches in ${c.indexed_lines} indexed ability lines.`,
            `Keine Treffer auf dieser Seite. ${answer.match_count} Treffer in ${c.indexed_lines} erfassten Fähigkeitszeilen.`
          );
        } else {
          const range = `${answer.offset + 1}–${answer.offset + answer.rows.length}`;
          status.textContent = copy(
            `${range} of ${answer.match_count} matches in ${c.indexed_lines} indexed ability lines.`,
            `${range} von ${answer.match_count} Treffern in ${c.indexed_lines} erfassten Fähigkeitszeilen.`
          );
          results.replaceChildren(...answer.rows.map((row, index) =>
            h("li", {}, h("b", {}, row.face), h("p", {class: "pre-line"}, row.text),
              cardEvidence({h, api, evidenceScope}, row, `tam-evidence-${index}`, live),
              shortlist ? h("button", {type: "button", class: "small", onclick: event => {
                if (live()) shortlist.openCard({oracle_id: row.oracle_id, name: row.face}, event.currentTarget);
              }}, copy("Mark card", "Karte merken")) : null)));
        }
      } catch (error) {
        if (!live()) return;
        previousOffset = nextOffset = null;
        status.textContent = copy("Could not load local ability lines. Search to try again.",
          "Lokale Fähigkeitszeilen konnten nicht geladen werden. Suche erneut.");
      }
      updatePager();
    }
    form.addEventListener("submit", event => {
      event.preventDefault();
      if (!recheckScope(session)) return;
      filters = {q: phrase.value, prefix: prefix.value};
      // Reset page navigation before loading a different search.
      previousOffset = nextOffset = null;
      updatePager();
      load(0);
    });
    prev.addEventListener("click", () => { if (previousOffset !== null) load(previousOffset); });
    next.addEventListener("click", () => { if (nextOffset !== null) load(nextOffset); });
    selectView(initialView, true);
  }

  return {eligible, control, closed, recheckScope};
})();
