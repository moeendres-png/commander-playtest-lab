"use strict";
// BUILD-only text search on known local public facts. No account or deck data is requested.
const StudioTamAbilities = (() => {
  const TAM = "Tam, the Possibility";
  const OPEN_ID = "tam-ability-finder-open";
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
    (previous.trigger.isConnected ? previous.trigger : document.getElementById(OPEN_ID))?.focus();
  }

  // The shared modal may have closed or been replaced, or the open deck may
  // have lost its sole Tam commander. A revoked finder never regains authority.
  function recheckScope(session = active) {
    if (!session || active !== session) return false;
    if (!session.panel.isConnected || session.modal.hidden) {
      active = null;
      return false;
    }
    if (session.canOpen()) return true;
    const hadFocus = session.panel.contains(document.activeElement);
    active = null; // skip normal close's restoration to the now-ineligible launcher
    session.closeModal();
    if (hadFocus) session.focusAfterRevocation();
    return false;
  }

  function control({h, api, modal, box, closeModal, canOpen = () => true, focusAfterRevocation = () => {}}) {
    return h("div", {class: "actions"}, h("button", {
      type: "button", class: "small", id: OPEN_ID, "aria-haspopup": "dialog",
      onclick: event => {
        if (canOpen()) open({h, api, modal, box, closeModal, canOpen, focusAfterRevocation}, event.currentTarget);
      },
    }, copy("Find Planeswalker abilities", "Planeswalker-Fähigkeiten finden")));
  }

  function open({h, api, modal, box, closeModal, canOpen, focusAfterRevocation}, trigger) {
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
    const panel = h("section", {role: "dialog", "aria-modal": "true", "aria-labelledby": title.id},
      title, h("div", {class: "actions"}, close),
      h("p", {class: "note"}, copy(
        "From the local Scryfall Oracle catalog, not a complete list or a playability check. Search uses the recorded Oracle text.",
        "Aus dem lokalen Scryfall-Oracle-Katalog, keine vollständige Liste oder Spielbarkeitsprüfung. Die Suche nutzt den gespeicherten Oracle-Text."
      )),
      form, status, coverage, h("div", {class: "actions"}, prev, next), results);
    box.className = "plain";
    box.replaceChildren(panel);
    modal.hidden = false;
    const session = {panel, trigger, modal, closeModal, canOpen, focusAfterRevocation};
    active = session;
    phrase.focus();

    // Focus stays in this dialog; the shared BUILD modal still closes on Escape or backdrop.
    panel.addEventListener("keydown", event => {
      if (event.key !== "Tab") return;
      const controls = panel.querySelectorAll("input, select, button:not([disabled])");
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
      if (!recheckScope(session)) return;
      const current = ++sequence;
      const live = () => current === sequence && recheckScope(session);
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
          results.replaceChildren(...answer.rows.map(row =>
            h("li", {}, h("b", {}, row.face), h("p", {class: "pre-line"}, row.text))));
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
    load(0);
  }

  return {eligible, control, closed, recheckScope};
})();
