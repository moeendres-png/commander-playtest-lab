"use strict";

// Variant-scoped workspace. The Finder remains the authority for selected card
// details; the existing shortlist owns all quote/image opt-ins and draft writes.
const StudioTamDecision = (() => {
  const ID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
  const DAY = /^20[0-9]{2}-[0-9]{2}-[0-9]{2}$/;
  const SOURCE = {
    local_tam_decklists: ["Local Tam lists", "Lokale Tam-Listen"],
    imported_edhrec_view: ["Imported EDHREC view", "Importierte EDHREC-Ansicht"],
    imported_tam_evidence: ["Imported TAM evidence", "Importierte TAM-Evidenz"],
  };
  const roles = [
    ["fixing", "General colour fixing", "Allgemeine Farbfixierung"],
    ["conditional_fixing", "Conditional colour fixing", "Bedingte Farbfixierung"],
    ["restricted_fixing", "Restricted colour fixing", "Eingeschränkte Farbfixierung"],
    ["red_mana", "Red mana only", "Nur rotes Mana"],
    ["colorless_mana", "Colourless mana", "Farbloses Mana"],
    ["protection", "Protection", "Schutz"], ["recovery", "Recovery", "Wiederaufbau"],
    ["card_advantage", "Card advantage", "Kartenvorteil"], ["card_selection", "Card selection", "Kartenauswahl"],
    ["board_control", "Board control", "Feldkontrolle"], ["interaction", "Interaction", "Interaktion"],
    ["counters", "Loyalty and counters", "Loyalität und Marken"], ["finisher", "Finisher", "Siegoption"],
  ];
  const roleKeys = new Set(roles.map(([role]) => role));
  const arr = values => Array.isArray(values) ? values : [];
  const text = value => typeof value === "string" ? value : "";
  const day = value => {
    if (!DAY.test(text(value))) return "";
    const time = new Date(value + "T00:00:00.000Z");
    return Number.isFinite(+time) && time.toISOString().slice(0, 10) === value ? value : "";
  };
  const sourceURL = value => {
    try {
      if (!/^https:\/\//.test(value) || /[\s\u0000-\u001f]/.test(value)) return null;
      const url = new URL(value);
      return url.protocol === "https:" && !url.username && !url.password ? url.href : null;
    } catch { return null; }
  };

  function contextKey(value) {
    if (!value || !["deck_id", "branch", "revision_id"].every(key => (
      typeof value[key] === "string" && value[key].length > 0
    )) || typeof value.draft_stamp !== "string" || !Number.isSafeInteger(value.epoch) ||
      value.epoch < 0) return null;
    return JSON.stringify([value.deck_id, value.branch, value.revision_id, value.draft_stamp, value.epoch]);
  }

  function capture(item) {
    if (!item || !ID.test(text(item.oracle_id)) || !text(item.name).trim() ||
      typeof item.oracle_text !== "string") return null;
    const ownership = ["owned", "not_owned"].includes(item.ownership) ? item.ownership : "unknown";
    const oracleRoles = arr(item.oracle_roles).filter(role => roleKeys.has(role));
    const notes = arr(item.guide_notes).flatMap(note => {
      if (!note || !text(note.source_title) || !day(note.source_date)) return [];
      const url = sourceURL(note.source_url);
      if (!url) return [];
      const pick = note.recommendation;
      const recommendation = note.relationship === "recommended_for_role" && pick &&
        text(pick.why_en).trim() && text(pick.why_de).trim() ? {
          roles: arr(pick.roles).filter(role => roleKeys.has(role)),
          en: pick.why_en, de: pick.why_de,
        } : null;
      return [{
        title: note.source_title, url, date: note.source_date,
        jobs: sourceURL(note.mechanics_url) && typeof StudioTamDiscovery !== "undefined"
          ? StudioTamDiscovery.jobLabels(note.jobs) : [],
        mechanics: sourceURL(note.mechanics_url),
        recommendation: recommendation?.roles.length ? recommendation : null,
        transfer: text(note.transfer_en) && text(note.transfer_de)
          ? [note.transfer_en, note.transfer_de] : null,
      }];
    });
    const usage = arr(item.inclusion).flatMap(row => {
      if (!row || !Object.hasOwn(SOURCE, row.source) || !text(row.cohort)) return [];
      const valid = ["recorded", "lower_bound"].includes(row.status) &&
        Number.isSafeInteger(row.n) && Number.isSafeInteger(row.total) &&
        row.total > 0 && row.n >= 0 && row.n <= row.total;
      return [{
        source: row.source, cohort: row.cohort, date: day(row.snapshot_date),
        ref: text(row.snapshot_ref), status: valid ? row.status : "unknown",
        result: valid ? `${row.n}/${row.total}` : "",
      }];
    });
    const dec = item.decision && typeof item.decision === "object" ? item.decision : {};
    const purpose = value => value && ["proven", "conditional", "paid", "chosen_on_entry",
      "cast_only", "not_for_activation"].includes(value.status)
      ? {status: value.status, colors: arr(value.colors).filter(c => "WUBRG".includes(c))}
      : {status: "unknown", colors: []};
    const cov = dec.guide_coverage;
    const coverage = cov && typeof cov === "object" &&
      ["recommended_rows", "recommended_cards", "in_finder_pack"].every(k =>
        Number.isSafeInteger(cov[k]) && cov[k] >= 0) &&
      cov.in_finder_pack <= cov.recommended_cards &&
      cov.recommended_cards <= cov.recommended_rows &&
      Number.isSafeInteger(cov.resolved_identities) && cov.resolved_identities >= 0 &&
      Number.isSafeInteger(cov.unresolved_names) && cov.unresolved_names >= 0 &&
      Number.isSafeInteger(cov.pack_size) && cov.pack_size >= cov.in_finder_pack &&
      cov.table_evidence === "four_player" && day(cov.retrieved_at)
      ? cov : null;
    return {id: item.oracle_id, name: item.name, ownership,
      castPurpose: purpose(dec.cast_planeswalkers),
      activationPurpose: purpose(dec.tam_activation),
      manaModes: arr(dec.mana_modes).filter(v => v && typeof v === "object" &&
        ["free", "paid", "conditional", "chosen_on_entry", "cast_only", "restricted",
          "substitution", "granted", "type_change", "color_change",
          "amplification", "colorless"].includes(v.kind)).map(v => ({
          kind: v.kind,
          colors: arr(v.colors).filter(c => "WUBRG".includes(c)),
          restriction: ["planeswalker", "legendary", "other_spell"].includes(v.restriction)
            ? v.restriction : null,
          face: text(v.face) ? v.face : "",
          amount: Number.isSafeInteger(v.amount) && v.amount > 0 ? v.amount : null,
        })),
      walkerFunctions: arr(dec.walker_functions).filter(v => v && typeof v === "object" &&
        typeof v.function === "string" && ["guide", "job"].includes(v.evidence)),
      subtypes: arr(dec.planeswalker_subtypes).filter(v => typeof v === "string" && v),
      subtypesAlternative: dec.planeswalker_subtypes_alternative === true,
      guideCoverage: coverage,
      oracle: item.oracle_text, date: day(item.catalog_date),
      manaCost: text(item.mana_cost),
      planeswalker: /(^|\s)Planeswalker(\s|$)/.test(text(item.type_line).split("—")[0]),
      legendary: /(^|\s)Legendary(\s|$)/.test(text(item.type_line).split("—")[0]),
      header: [text(item.type_line), text(item.mana_cost)].filter(Boolean).join(" · "),
      oracleRoles, notes, usage, evidence: item.evidence, partial: item.limited === true,
      opponentWording: arr(item.facts).includes("opponents_text")};
  }

  const walkerFunctionLabels = {
    protection: ["Protection", "Schutz"], recovery: ["Recovery", "Wiederaufbau"],
    self_combat: ["Attack limit protects this walker", "Angriffsgrenze schützt diesen Walker"],
    team_combat: ["Restricts attacks against your walkers", "Beschränkt Angriffe auf deine Walker"],
    blocker_now: ["Blockers via loyalty activation", "Blocker per Loyalitätsfähigkeit"],
    blocker_later: ["Blocker needs a later spell", "Blocker braucht weiteren Spruch"],
    wipe_response: ["Shelters before a wipe", "Schützt vor Massenentfernung"],
    grave_rebuild: ["Graveyard recovery", "Wiederaufbau aus dem Friedhof"],
  };

  function faceReader(h, copy, card, supplied = {}, permitted, visible) {
    // Visibility gates new actions, but an explicitly requested image may settle while hidden.
    const canInteract = () => visible() && permitted();
    // Split only an unambiguous corresponding pair, never guess which text is the reverse.
    const names = card.name.split(" // "), rules = card.oracle.split(/\r?\n\/\/\r?\n/);
    const paired = names.length === 2 && rules.length === 2;
    let two = paired || !!supplied?.back;
    let index = 0, enlarged = false;
    const images = [null, null], state = ["idle","idle"], textMode = [false,false];
    const label = () => index ? copy("Back", "Rückseite") : copy("Front", "Vorderseite");
    const holder = h("div", {class:"tam-dc-face-media"});
    const caption = h("p", {class:"tam-dc-face-name"});
    const flip = h("button", {type:"button", class:"small", onclick: () => {
      if (!canInteract() || !two) return; index = 1 - index; show();
    }}, copy("Other face", "Andere Seite"));
    const zoom = h("button", {type:"button", class:"small", "aria-expanded":"false", onclick: () => {
      if (!canInteract()) return; size(!enlarged);
    }}, copy("Enlarge", "Vergrößern"));
    flip.hidden = !two;
    const load = h("button", {type:"button", class:"small", onclick: () => {
      if (!canInteract() || state[index] === "loading") return;
      if (state[index] === "ready") { textMode[index] = !textMode[index]; show(); return; }
      const side = index, url = supplied?.[side ? "back" : "front"];
      if (!url) return;
      const image = h("img", {referrerPolicy:"no-referrer", crossOrigin:"anonymous",
        alt:(paired ? names[side] : card.name) + " · " + label()});
      images[side]?.remove?.(); images[side] = image;
      state[side] = "loading"; textMode[side] = false;
      image.addEventListener("load", () => {
        if (!permitted() || images[side] !== image) return;
        state[side] = "ready"; if (index === side) show();
      }, {once:true});
      image.addEventListener("error", () => {
        if (!permitted() || images[side] !== image) return;
        state[side] = "error"; if (index === side) show();
      }, {once:true});
      holder.append(image); image.src = url; show();
    }}, copy("Load this face · Scryfall", "Diese Seite laden · Scryfall"));
    const oracle = h("p", {class:"tam-dc-face-oracle"});
    const region = h("div", {class:"tam-dc-face", onkeydown:event => {
      if (event.key === "Escape" && enlarged && canInteract()) {
        event.preventDefault(); event.stopPropagation(); size(false); zoom.focus();
      }
    }}, caption, holder, h("div", {class:"tam-dc-face-controls"}, flip, zoom, load));
    function size(on) {
      enlarged = on;
      region.setAttribute("data-enlarged", String(on));
      zoom.setAttribute("aria-expanded", String(on));
      zoom.textContent = on ? copy("Reduce", "Verkleinern") : copy("Enlarge", "Vergrößern");
    }
    function show() {
      const current = paired ? rules[index] : card.oracle;
      const name = paired ? names[index] : card.name;
      caption.textContent = two ? name + " · " + label() : card.header;
      oracle.textContent = (state[index] === "error" ? copy("Image unavailable. ", "Bild nicht verfügbar. ") : "") +
        (current || copy("No Oracle text in the local record.", "Im lokalen Eintrag fehlt der Oracle-Text."));
      if (!holder.contains(oracle)) holder.append(oracle);
      oracle.hidden = state[index] === "ready" && !textMode[index];
      images.forEach((image, i) => { if (image) image.hidden = i !== index || !oracle.hidden; });
      load.hidden = !supplied?.[index ? "back" : "front"];
      // Keep the focused native control while loading, on failure and after success.
      if (!load.hidden) {
        load.setAttribute("aria-disabled", String(state[index] === "loading"));
        load.textContent = state[index] === "loading" ? copy("Loading image…", "Bild wird geladen …")
          : state[index] === "error" ? copy("Retry image · Scryfall", "Bild neu laden · Scryfall")
            : state[index] !== "ready" ? copy("Load this face · Scryfall", "Diese Seite laden · Scryfall")
              : textMode[index] ? copy("Show loaded image", "Geladenes Bild anzeigen") : copy("Read Oracle text", "Oracle-Text lesen");
      }
    }
    show();
    return {element:region, update(next) {
      if (!permitted() || !next) return;
      supplied = next; two = paired || !!supplied.back; flip.hidden = !two; show();
    }};
  }

  function mount({h, copy, scope, live, visible = () => true, paymentVisible = visible, openDraftAction, refocus,
    pinsChanged = () => {}, catalogActions = () => true}) {
    const purposeText = purpose => {
      const status = {
        proven: copy("proven", "belegt"), conditional: copy("conditional", "bedingt"),
        paid: copy("paid option", "bezahlte Option"),
        chosen_on_entry: copy("colour chosen on entry", "Farbe beim Ins-Spiel-Kommen gewählt"),
        cast_only: copy("restricted to casting", "nur zum Casten"),
        not_for_activation: copy("cannot pay the activation", "kann die Aktivierung nicht zahlen"),
        unknown: copy("unknown", "unbekannt"),
      }[purpose.status];
      return purpose.colors.length ? `${status} · ${purpose.colors.join("")}` : status;
    };
    const title = h("h3", {id: "tam-decision-heading", tabIndex: -1}, copy("Decision table", "Entscheidungstisch"));
    const status = h("p", {class: "tam-dc-status", role: "status", "aria-atomic": "true"});
    const tray = h("details", {class: "tam-decision"});
    const toggle = h("summary", {}, copy("Decision table · 0/4", "Entscheidungstisch · 0/4"));
    const content = h("div", {class: "tam-dc-body"});
    tray.append(toggle, h("div", {class: "tam-dc-heading"}, title, status), content);
    let stamp = contextKey(scope());
    const compare = StudioTamCompare.create(scope);
    const catalog = new WeakMap(), nodes = new WeakMap();
    const scenario = new Map(); // Explicit scenario inputs, independent of comparison membership.
    const scenarioList = h("div", {class: "tam-mana-scenario"});
    let onPinsChanged = () => {}, matchPublicReview = () => null, membershipVersion = 0;
    const getEntry = id => compare.snapshot().find(entry => entry.id === id);
    const payability = typeof StudioTamPayability !== "undefined"
      ? StudioTamPayability.mountSection({h, copy, canChange: () => paymentVisible() && valid(),
          getResources: () => [...scenario.values()],
          getWalkers: () => [...scenario.values()].filter(card => card.planeswalker && card.manaCost)})
      : null;
    if (payability) { payability.details.append(scenarioList); tray.append(payability.details); }
    const maxScenarioCards = typeof StudioTamPayability !== "undefined" && Number.isSafeInteger(StudioTamPayability.MAX_RESOURCES)
      ? StudioTamPayability.MAX_RESOURCES : 32;
    function scenarioChanged() {
      if (!payability) return;
      scenarioList.replaceChildren(h("p", {class: "note"}, copy(
        `Scenario cards (${scenario.size}/${maxScenarioCards}). Comparing cards does not change this scenario.`,
        `Szenariokarten (${scenario.size}/${maxScenarioCards}). Vergleichen ändert dieses Szenario nicht.`)),
        ...[...scenario.values()].map(card => h("button", {type:"button", class:"small", onclick: () => {
          if (!paymentVisible() || !valid() || scenario.get(card.id) !== card) return;
          scenario.delete(card.id);
          payability.state.tapped.delete(card.id);
          if (payability.state.walkerId === card.id) payability.state.walkerId = null;
          scenarioChanged(); payability.details.querySelector?.("summary")?.focus();
        }}, copy("Remove from scenario: ", "Aus Szenario entfernen: ") + card.name)));
      payability.refresh();
    }
    function draw(message = "") {
      const entries = compare.snapshot();
      toggle.textContent = copy(`Decision table · ${entries.length}/4`, `Entscheidungstisch · ${entries.length}/4`);
      status.textContent = message;
      if (!entries.length) {
        content.replaceChildren(h("p", {class: "note"}, copy(
          "Compare up to four cards from discovery, the shortlist, or a local tier file. No deck changes.",
          "Vergleiche bis zu vier Karten aus Suche, Merkliste oder lokaler Tierliste. Dein Deck bleibt unverändert.")));
        onPinsChanged();
        return;
      }
      const reviewed = entries.flatMap(e => e.fields.review.value ? [e.fields.review.value] : []);
      const sameRole = reviewed.length >= 2 ? new Set(reviewed.map(r => r.role)).size === 1 : null;
      const snapshots = entries.map(e => catalog.get(e.handle)).filter(Boolean);
      const covered = roles.flatMap(([role, en, de]) => {
        const n = snapshots.filter(card => card.oracleRoles.includes(role) ||
          card.notes.some(note => note.recommendation?.roles.includes(role))).length;
        return n ? [h("li", {}, `${copy(en, de)} · ${n}/${snapshots.length}`)] : [];
      });
      const chips = covered.length ? h("ul", {class: "tam-dc-roles", "aria-label": copy(
        "Recorded roles among these selections, not deck coverage",
        "Belegte Rollen dieser Auswahl, nicht Deckabdeckung")}, ...covered) : h("p", {class: "note"}, copy(
        "No evidenced jobs for these selections.", "Keine belegte Aufgabe in dieser Auswahl."));
      // Face-dependent subtypes are not jointly counted on one board.
      const boardSubtypes = [...new Set(snapshots.filter(card => !card.subtypesAlternative)
        .flatMap(card => card.subtypes))];
      const coverage = snapshots.find(card => card.guideCoverage)?.guideCoverage;
      content.replaceChildren(...[h("p", {class: "tam-dc-kicker"}, copy("Known jobs among catalog selections", "Belegte Aufgaben unter den Katalogkarten")),
        chips, sameRole === null ? null : h("p", {class:"note"}, sameRole ?
          copy("Local reviews: same primary role.", "Lokale Checks: gleiche Hauptrolle.") :
          copy("Local reviews: different roles, not direct replacements.", "Lokale Checks: verschiedene Rollen, nicht direkt austauschbar.")),
        boardSubtypes.length ? h("p", {class: "tam-dc-sub"}, copy(
          `Planeswalker subtypes on this hypothetical board (each once, no guarantee): ${boardSubtypes.join(" · ")}`,
          `Planeswalker-Subtypen auf diesem hypothetischen Board (jeder einmal, keine Garantie): ${boardSubtypes.join(" · ")}`)) : null,
        coverage ? h("details", {class: "tam-dc-sub"}, h("summary", {}, copy("About this guide sample", "Zur Guide-Stichprobe")), copy(
          `Guide evidence (snapshot ${coverage.retrieved_at}): ${coverage.recommended_rows} positive guide statements on ${coverage.recommended_cards} raw names (${coverage.resolved_identities} resolved identities, ${coverage.unresolved_names} unknown); ${coverage.in_finder_pack}/${coverage.pack_size} packaged starter cards. Guides for a standard four-player context; no measured 6–8-seat suitability.`,
          `Guide-Evidenz (Stand ${coverage.retrieved_at}): ${coverage.recommended_rows} positive Guide-Aussagen zu ${coverage.recommended_cards} Roh-Namen (${coverage.resolved_identities} aufgelöste Identitäten, ${coverage.unresolved_names} unbekannt); ${coverage.in_finder_pack}/${coverage.pack_size} Starter-Karten im Pack. Guides für den üblichen 4-Spieler-Kontext; keine gemessene Tauglichkeit für 6–8 Sitze.`)) : null, h("div", {class: "tam-dc-scroll"}, h("div", {class: "tam-dc-grid", "data-count": entries.length},
          ...entries.map(entry => {
            const card = catalog.get(entry.handle);
            let cached = nodes.get(entry.handle);
            if (!cached || cached.card !== card) {
              cached = renderCard(entry, card);
              nodes.set(entry.handle, cached);
            }
            const review = entry.fields.review.value;
            cached.review.textContent = review ? copy(
              `${review.score}/100 · ${review.role} · provisional local rating · ${review.reviewedOn}. ${review.note}`,
              `${review.score}/100 · ${review.role} · vorläufige lokale Bewertung · ${review.reviewedOn}. ${review.note}`)
              : entry.fields.review.reason === "identity_conflict" ? copy(
                "Unknown · conflicting card names for this Oracle ID.",
                "Unbekannt · widersprüchliche Kartennamen für diese Oracle-ID.")
              : copy("Unknown · no active review for this ID.", "Unbekannt · kein aktiver Check für diese ID.");
            return cached.node;
          })))].filter(Boolean));
      onPinsChanged();
    }

    function valid() {
      const now = contextKey(scope());
      compare.scope(); // Observe revocation now, not only on a later async completion.
      if (stamp !== now || !live() || !now) {
        const rescueFocus = tray.contains(document.activeElement) || payability?.details.contains(document.activeElement);
        stamp = now;
        if (!live()) compare.close();
        scenario.clear(); scenarioChanged();
        payability?.reset();
        tray.open = false;
        draw();
        if (rescueFocus) refocus();
        return false;
      }
      return true;
    }

    function renderCard(entry, selected) {
      // A file-only rating is never used as a catalog lookup, not even for its image.
      const card = selected ?? capture({oracle_id: entry.id, name: entry.name, oracle_text: ""});
      const authorized = () => valid() && getEntry(entry.id)?.handle === entry.handle &&
        catalog.get(entry.handle) === selected;
      const titleText = (en, de) => h("h5", {class:"tam-dc-kicker"}, copy(en, de));
      const section = (en,de,...parts) => h("section", {class:"tam-dc-field"}, titleText(en,de), ...parts);
      const review = h("p", {class:"tam-dc-sub"});
      const unknown = () => h("p", {class:"note"}, copy("Unknown", "Unbekannt"));
      const ownership = {
        owned: copy("Owned", "Im Besitz"),
        not_owned: copy("Not owned", "Nicht im Besitz"),
        unknown: copy("Ownership unknown", "Besitz unbekannt"),
      }[card.ownership];
      const guide = card.notes.find(note => note.recommendation);
      const hypothesis = card.notes.find(note => note.transfer);
      const job = card.notes.find(note => note.jobs.length);
      const labels = keys => roles.filter(([role]) => keys.includes(role)).map(([, en, de]) => copy(en, de)).join(" · ");
      const inside = method => event => {
        if (visible() && authorized()) method(event);
      };
      const remove = h("button", {type: "button", class: "small", "aria-label": copy(
        `Remove ${card.name} from comparison · ${card.id}`, `${card.name} aus dem Vergleich entfernen · ${card.id}`),
        onclick: inside(() => {
          compare.remove(entry.handle); membershipVersion++;
          draw(copy(`${card.name} removed from comparison.`, `${card.name} aus dem Vergleich entfernt.`));
          pinsChanged();
          title.focus();
        }),
      }, copy("Remove", "Entfernen"));
      const inspect = !selected ? null : h("button", {type: "button", class: "small primary",
        onclick: inside(event => { if (catalogActions()) openDraftAction(card.id, card.name, event.currentTarget,
          () => visible() && authorized() && catalogActions(), extras => {
            if (!visible() || !authorized() || !catalogActions()) return;
            const update = extras(authorized, card.ownership);
            if (!update) return;
            face.update(update.faces);
            if (update.annotation) annotation.replaceChildren(update.annotation);
          }); else status.textContent = copy("Open Card discovery to see catalog options.", "Öffne die Kartensuche für die Katalogoptionen."); }),
      }, copy("Open card options", "Kartenoptionen öffnen"));
      const supplemental = card.extras?.(authorized, card.ownership);
      const face = faceReader(h, copy, card, supplemental?.faces, authorized, visible);
      const annotation = h("div", {}, supplemental?.annotation ?? unknown());
      const addScenario = !selected || !payability ? null : h("button", {type:"button", class:"small tam-mana-select", onclick: inside(() => {
        if (!paymentVisible() || !catalogActions()) return;
        if (!scenario.has(card.id) && scenario.size >= maxScenarioCards) {
          status.textContent = copy(
            `Maximum ${maxScenarioCards} scenario cards selected. Remove one in Mana payment first.`,
            `Maximal ${maxScenarioCards} Szenariokarten gewählt. Entferne zuerst eine unter Mana-Zahlbarkeit.`); return;
        }
        scenario.set(card.id, card); scenarioChanged(); payability.details.open = true;
        status.textContent = copy("Selected for mana scenario: ", "Für Mana-Szenario gewählt: ") + card.name;
      })}, copy("Use in mana scenario", "Im Mana-Szenario nutzen"));
      const orderSources = typeof StudioTamDiscovery !== "undefined"
        ? StudioTamDiscovery.evidenceSources?.(h, card, null) : null;
      const usage = h("details", {},
        h("summary", {}, copy("Usage by source", "Inklusion nach Quelle")),
        card.usage.length ? h("ul", {}, ...card.usage.map(row => h("li", {},
          [copy(...SOURCE[row.source]), row.cohort, row.date || copy("Source date unknown", "Quelldatum unbekannt"), row.ref,
            row.status === "recorded" ? row.result : row.status === "lower_bound" ?
              copy(`At least ${row.result}`, `Mindestens ${row.result}`) : copy("Unknown", "Unbekannt")].filter(Boolean).join(" · "))))
          : orderSources ? null : h("p", {class: "note"}, copy("No matching usage evidence recorded.", "Keine passenden Inklusionsbelege erfasst.")),
        orderSources,
        card.partial ? h("p", {class: "note"}, copy("Partial coverage.", "Teilweise Abdeckung.")) : null);
      const node = h("article", {role:"article", class: "tam-dc-card", "aria-label": card.name},
        h("header", {class:"tam-dc-face-head"}, h("h4", {}, card.name), face.element),
        section("Card identity", "Kartenidentität", h("p", {}, card.header), h("code", {}, card.id),
          h("p", {class:"tam-dc-stock", "data-stock":card.ownership}, ownership),
          h("p", {class:"note"}, selected ? copy("Commander-legal in this catalog; draft not checked.",
            "Im Katalog Commander-legal; Entwurf nicht geprüft.") : copy("Commander legality unknown.", "Commander-Legalität unbekannt."))),
        section("Local rating", "Lokale Bewertung", review),
        section("Role & mechanics", "Rolle & Mechanik",
        job ? h("p", {class: "tam-dc-sub"}, h("a", {href: job.mechanics, target: "_blank",
          rel: "noopener noreferrer"}, job.jobs.join(" · "))) : null,

        h("p", {class: "tam-dc-sub"}, copy("Local catalog", "Lokaler Katalog"), " · ",
          card.date || copy("Source date unknown", "Quelldatum unbekannt")),
        card.oracleRoles.length ? h("p", {class: "tam-dc-sub"}, labels(card.oracleRoles)) : unknown()),
        section("Mana purposes", "Mana-Zwecke",
        h("p", {class: "tam-dc-sub"}, copy("Casting planeswalkers: ", "Planeswalker casten: "),
          purposeText(card.castPurpose)),
        h("p", {class: "tam-dc-sub"}, copy("Tam’s WUBRG activation: ", "Tams WUBRG-Aktivierung: "),
          purposeText(card.activationPurpose)),
        card.manaModes.length ? h("p", {class: "tam-dc-sub"},
          copy("Mana modes: ", "Mana-Modi: "),
          card.manaModes.map(mode => {
            const restriction = mode.restriction === "planeswalker"
              ? copy("planeswalker spells only", "nur Planeswalker-Zauber")
              : mode.restriction === "legendary"
                ? copy("legendary spells only", "nur legendäre Zauber")
                : mode.restriction === "other_spell"
                  ? copy("other spells only", "nur andere Zauber") : "";
            const kindLabel = {
              granted: copy("granted to other permanents", "an andere Permanents verliehen"),
              type_change: copy("land type change", "Landtypänderung"),
              color_change: copy("permanents become all colours", "Permanents werden alle Farben"),
              amplification: copy("amplifies mana", "verstärkt Mana"),
              substitution: copy("payment substitution", "Zahlungsersetzung"),
              colorless: copy("colourless mana", "farbloses Mana"),
            }[mode.kind] || mode.kind;
            return [kindLabel, mode.amount ? `${mode.amount} {C}`
              : mode.kind === "colorless" ? copy("amount board-bound", "Menge boardabhängig")
              : mode.colors.join("") || copy("colours board-bound", "Farben boardabhängig"),
              restriction, mode.face].filter(Boolean).join(" · ");
          }).join(" | ")) : null),
        section("Planeswalker", "Planeswalker", card.walkerFunctions.length ? h("p", {class: "tam-dc-sub"},
          copy("Walker function / protection / recovery: ", "Walker-Funktion / Schutz / Recovery: "),
          card.walkerFunctions.map(fn => `${copy(...(walkerFunctionLabels[fn.function] || [fn.function, fn.function]))} (${fn.evidence === "guide" ? copy("guide-described", "laut Guide") : copy("mechanical job", "mechanische Aufgabe")})`).join(" · ")) : null,
        card.subtypes.length ? h("p", {class: "tam-dc-sub"},
          copy("Planeswalker subtypes: ", "Planeswalker-Subtypen: "), card.subtypes.join(" · "),
          card.subtypesAlternative ? copy(" (face-dependent)", " (seitenabhängig)") : "") : null,
          !card.subtypes.length && !card.walkerFunctions.length ? unknown() : null),
        section("Guide & table", "Guide & Tisch", guide ? h("section", {class: "tam-dc-guide"},
          h("strong", {}, copy("Guide recommendation", "Guide-Empfehlung")),
          h("p", {}, labels(guide.recommendation.roles), " · ", copy(guide.recommendation.en, guide.recommendation.de)),
          h("a", {href: guide.url, target: "_blank", rel: "noopener noreferrer"}, `${guide.title} · ${guide.date}`)) : null,
        hypothesis ? h("p", {class: "tam-dc-table"}, h("strong", {}, copy(
          "Idea for 6–8 seats, not measured: ", "Idee für 6–8 Sitze, nicht gemessen: ")),
        copy(...hypothesis.transfer), " · ", h("a", {href: hypothesis.url, target: "_blank", rel: "noopener noreferrer"},
          `${hypothesis.title} · ${hypothesis.date}`)) : card.opponentWording ? h("p", {class: "tam-dc-table"}, copy(
          "Oracle mentions opponents or other turns. No measured 6–8-seat results.",
          "Der Oracle-Text nennt Gegner oder andere Züge. Keine Messung mit 6–8 Sitzen.")) : null, !guide && !hypothesis && !card.opponentWording ? unknown() : null),
        section("List inclusion", "Listen-Inklusion", usage),
        section("Selected-card details", "Details zur ausgewählten Karte", annotation),
        h("footer", {}, inspect, remove, addScenario));
      return {node, review, card:selected};
    }

    function add(item, token, selectionLive, extras = null) {
      if (!visible() || !valid() || token !== compare.scope() || !selectionLive()) return false;
      const card = capture(item);
      if (!card) return false;
      const pick = compare.pick(compare.scope(), card.id, card.name);
      if (pick.status === "identity_conflict") {
        draw(copy("Catalog names disagree for this Oracle ID. Existing pin kept.",
          "Katalognamen für diese Oracle-ID widersprechen sich. Bisherige Karte bleibt im Vergleich."));
        return false;
      }
      const previous = pick.handle && catalog.get(pick.handle);
      if (pick.status === "added") membershipVersion++;
      const match = matchPublicReview(card.id);
      if (pick.handle && match) compare.setReview(pick.handle, match.file, match.row, match.date);
      if (pick.handle && (extras || !previous)) catalog.set(pick.handle, {...card, extras});
      draw(pick.status === "full" ? copy("Four cards pinned. Remove one to compare another.",
        "Vier Karten vorgemerkt. Entferne eine für einen neuen Vergleich.") :
        previous ? copy("Already in comparison.", "Bereits im Vergleich.") :
        copy(`${card.name} pinned. No deck change.`, `${card.name} vorgemerkt. Keine Deckänderung.`));
      if (pick.handle && previous !== catalog.get(pick.handle)) pinsChanged();
      tray.open = true; title.focus();
      return true;
    }
    function action(item, selectionLive) {
      const token = compare.scope();
      return h("button", {type: "button", class: "small", onclick: () => add(item, token, selectionLive)},
        copy("Compare this card", "Diese Karte vergleichen"));
    }
    function toggleReview(file, row, reviewedOn) {
      if (!visible() || !valid()) return;
      const state = compare.reviewState(file, row);
      if (state === "selected") {
        const entry = getEntry(row.oracle_id);
        if (!entry || !compare.remove(entry.handle)) return;
      } else if (state !== "available" ||
          compare.pickReviewed(compare.scope(), file, row, reviewedOn).status !== "added") return;
      membershipVersion++;
      draw(); pinsChanged(); tray.open = true;
    }
    scenarioChanged(); draw();
    return {tray, payment: payability?.details, action, add, recheck: valid, key: contextKey, ticket:compare.scope,
      close() { compare.close(); scenario.clear(); scenarioChanged(); payability?.reset(); draw(); },
      requestFor(id) {
        const scopeTicket = compare.scope(), before = getEntry(id)?.handle, serial = membershipVersion;
        return () => compare.scope() === scopeTicket && (before ? getEntry(id)?.handle === before : serial === membershipVersion);
      },
      onChange(fn) { onPinsChanged = fn; }, onMatch(fn) { matchPublicReview = fn; },
      reviewState: compare.reviewState,
      reviewFile() { membershipVersion++; const file = compare.renewReviewFile(); draw(); return file; },
      bindReview(file, rows, date) {
        for (const entry of compare.snapshot()) {
          const row = rows.get(entry.id);
          if (row) compare.setReview(entry.handle, file, row, date);
        }
        draw();
      }, toggleReview};
  }

  return {mount, contextKey, capture};
})();

// Optional local Tam Finder view. Ephemeral by default; only explicit browser-local snapshot actions.
const StudioTamProvisional = (() => {
  // Both caps apply: 1,653 UTF-8 rows with maximally long three-byte names/notes
  // need about 5.54 MiB with ordinary two-space indentation. Round up to 6 MiB;
  // the independent row cap also bounds lookup and the page picker.
  const maxMiB = 6;
  const maxBytes = maxMiB * 1024 * 1024;
  const maxRows = 2000;
  const pageSize = 12;
  const schema = "TAM_PROVISIONAL_CARD_REVIEW_V1";
  const snapshotKey = "commander-studio:tam:provisional-review:v1";
  const commander = "Tam, the Possibility";
  const rootFields = ["schema", "commander", "date", "calibration", "table_measurement", "rows"];
  const rowFields = ["oracle_id", "name", "score_0_100", "primary_role", "status", "oracle_review",
    "table_evidence", "note_de", "original_row_sha256"];
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
  const canonicalId = value => typeof value === "string" && value.length === 36 && uuid.test(value);
  const sha256 = /^[0-9a-f]{64}$/;
  const roles = new Map([
    ["walker", ["Planeswalker", "Planeswalker"]],
    ["land", ["Land", "Land"]],
    ["fixing_ramp", ["Fixing / ramp", "Farbfixierung / Ramp"]],
    ["interaction_single", ["Targeted interaction", "Gezielte Interaktion"]],
    ["interaction_wide", ["Broad interaction", "Breite Interaktion"]],
    ["advantage", ["Card advantage / engine", "Kartenvorteil / Engine"]],
    ["protection_recovery", ["Protection / recovery", "Schutz / Wiederaufbau"]],
    ["body_support", ["Creature / support", "Kreatur / Unterstützung"]],
    ["offense_finish", ["Offence / finisher", "Angriff / Abschluss"]],
    ["other", ["Other", "Sonstige"]],
  ]);
  // Frozen v0.3R6 display bands, not an assertion that a V1 file used this method.
  // V1 remains compatible with any integer score; off-grid values stay visible but unbanded.
  const bands = [
    [90, 100, "Exceptional", "Außergewöhnlich"],
    [75, 85, "High priority", "Hohe Priorität"],
    [60, 70, "Solid option", "Solide Option"],
    [45, 55, "Role filler", "Füllt die Rolle"],
    [30, 40, "Niche / test", "Nische / Test"],
    [15, 25, "Replace", "Eher ersetzen"],
    [0, 10, "No viable role", "Keine tragfähige Rolle"],
  ];
  const bandIndex = score => score % 5 === 0
    ? bands.findIndex(([low, high]) => score >= low && score <= high) : -1;
  const searchKey = value => value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
  const formatError = () => new Error("INVALID_LOCAL_TAM_REVIEW");
  const isFields = (value, names) => value !== null && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).length === names.length && names.every(name => Object.hasOwn(value, name));
  const nonblank = (value, max) => typeof value === "string" && value.length <= max && Boolean(value.trim()) &&
    !/[\u0000-\u001F\u007F-\u009F\u202A-\u202E\u2066-\u2069\uD800-\uDFFF]/u.test(value);
  function calendarDay(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const day = new Date(value + "T00:00:00Z");
    return !Number.isNaN(day.getTime()) && day.toISOString().slice(0, 10) === value;
  }

  // JSON.parse first establishes syntax. This second bounded scan catches duplicate keys that
  // JSON.parse would silently discard, including escaped spellings of the same key.
  function uniqueObjectKeys(text) {
    const tokens = /"(?:\\[\s\S]|[^"\\])*"|[{}\[\]:]/g;
    const stack = [];
    let prior = "";
    for (const [part] of text.matchAll(tokens)) {
      if (part === "{") stack.push(new Set());
      else if (part === "[") stack.push(null);
      else if (part === "}" || part === "]") stack.pop();
      else if (part === ":") {
        const key = JSON.parse(prior);
        const names = stack[stack.length - 1];
        if (names.has(key)) throw formatError();
        names.add(key);
      }
      if (stack.length > 3) throw formatError();  // Root, rows array, row; no nested values.
      prior = part;
    }
  }

  function parse(text) {
    if (typeof text !== "string" || text.length > maxBytes) throw formatError();
    const item = JSON.parse(text);
    if (!isFields(item, rootFields) || item.schema !== schema || item.commander !== commander ||
      !calendarDay(item.date) || item.calibration !== "NOT_ESTABLISHED" || item.table_measurement !== "UNMEASURED" ||
      !Array.isArray(item.rows) || item.rows.length < 1) throw formatError();
    if (item.rows.length > maxRows) throw new Error("TOO_MANY_LOCAL_TAM_REVIEWS");
    const ids = new Set(), hashes = new Set();
    for (const row of item.rows) {
      if (!isFields(row, rowFields) || !canonicalId(row.oracle_id) ||
        ids.has(row.oracle_id) || !nonblank(row.name, 240) || !Number.isInteger(row.score_0_100) ||
        row.score_0_100 < 0 || row.score_0_100 > 100 || !roles.has(row.primary_role) ||
        row.status !== "PROVISIONAL_SINGLE_MODEL" || row.oracle_review !== "PASS" ||
        row.table_evidence !== "UNMEASURED" || !nonblank(row.note_de, 800) ||
        typeof row.original_row_sha256 !== "string" || row.original_row_sha256.length !== 64 ||
        !sha256.test(row.original_row_sha256) ||
        hashes.has(row.original_row_sha256)) throw formatError();
      ids.add(row.oracle_id);
      hashes.add(row.original_row_sha256);
    }
    uniqueObjectKeys(text);
    return item;
  }

  function contextKey(value) {
    if (!value || !["deck_id", "branch", "revision_id"].every(key => (
      typeof value[key] === "string" && value[key].length > 0
    )) || typeof value.draft_stamp !== "string" || !Number.isSafeInteger(value.epoch) ||
      value.epoch < 0) return null;
    return JSON.stringify([value.deck_id, value.branch, value.revision_id, value.draft_stamp, value.epoch]);
  }

  // The host must supply its live, sole-Tam Finder authority as well as a revocable deck scope.
  function mount({h, copy, scope, live, refocus = () => {}, storage = () => globalThis.localStorage, decision, authority = live}) {
    const field = h("input", {id: "tam-provisional-file", type: "file", accept: ".json,application/json",
      disabled: true, "aria-describedby": "tam-provisional-explainer",
      onchange: event => load(event.currentTarget.files), oncancel: () => { if (recheck()) reset(); }});
    const lookup = h("input", {id: "tam-provisional-oracle", type: "search", maxLength: 80,
      spellcheck: false, autocomplete: "off", oninput: () => { if (recheck() && loaded) draw(); }});
    const lookupRow = h("div", {class: "actions", hidden: true},
      h("label", {for: "tam-provisional-oracle"}, copy("Exact Oracle ID (ignores filters)", "Exakte Oracle-ID (ohne Filter)")), lookup);
    const nameFilter = h("input", {id: "tam-provisional-name", type: "search", maxLength: 240,
      spellcheck: false, autocomplete: "off", oninput: filtersChanged});
    const roleFilter = h("select", {id: "tam-provisional-role", onchange: filtersChanged},
      h("option", {value: ""}, copy("All roles", "Alle Rollen")),
      ...Array.from(roles, ([key, labels]) => h("option", {value: key}, copy(...labels))));
    const filters = h("div", {class: "actions tam-local-filters"},
      h("label", {for: nameFilter.id}, copy("Card name", "Kartenname")), nameFilter,
      h("label", {for: roleFilter.id}, copy("Role", "Rolle")), roleFilter, lookupRow);
    const tierButton = h("button", {type: "button", "aria-pressed": "false", onclick: () => changeView("tier")},
      copy("Tier list", "Tierliste"));
    const searchButton = h("button", {type: "button", "aria-pressed": "true", onclick: () => changeView("search")},
      copy("Search & compare", "Suche & Vergleich"));
    const views = h("div", {class: "actions tam-local-views", role: "group", hidden: true,
      "aria-label": copy("Local Tam views", "Lokale Tam-Ansichten")}, tierButton, searchButton);
    const bandList = h("div", {class: "tam-local-bands"});
    const bandSummary = h("p", {class: "note"});
    const unbandedButton = h("button", {type: "button", class: "small", "aria-pressed": "false",
      onclick: () => selectBand(-1)});
    const tierPanel = h("section", {hidden: true, "aria-labelledby": "tam-local-tier-heading"},
      h("h3", {id: "tam-local-tier-heading"}, copy("Tier list", "Tierliste")),
      h("p", {class: "note"}, copy(
        "The v0.3R6 display bands group the imported scores. V1 does not identify a rating method or table size. These scores are not usage or measured performance.",
        "Die v0.3R6-Anzeigestufen gruppieren die importierten Punktzahlen. V1 nennt weder die Bewertungsmethode noch die Tischgröße. Die Punktzahlen zeigen weder Nutzung noch gemessene Leistung.")),
      bandSummary, bandList, unbandedButton);
    const clear = h("button", {type: "button", class: "small", hidden: true,
      onclick: () => { if (recheck()) { reset(); field.focus(); } }},
    copy("Clear active review", "Aktiven Check entfernen"));
    const remember = h("button", {id: "tam-provisional-remember", type: "button", class: "small",
      hidden: true, disabled: true, onclick: rememberSnapshot},
      copy("Save loaded file locally (replace saved copy)", "Geladene Datei lokal speichern (gespeicherte Kopie ersetzen)"));
    const restore = h("button", {id: "tam-provisional-restore", type: "button", class: "small",
      disabled: true, onclick: restoreSnapshot}, copy("Restore saved review", "Gespeicherten Check laden"));
    const forget = h("button", {id: "tam-provisional-forget", type: "button", class: "small",
      disabled: true, onclick: forgetSnapshot}, copy("Delete saved review", "Gespeicherten Check löschen"));
    const storageStatus = h("p", {role: "status", "aria-live": "polite", "aria-atomic": "true"});
    const status = h("p", {class: "tam-result-status", role: "status", "aria-live": "polite", "aria-atomic": "true"});
    const cards = h("ul", {id: "tam-provisional-results", class: "tam-result-list",
      "aria-label": copy("Local Tam card judgments", "Lokale Tam-Kartenchecks")});
    const pageChoice = h("select", {id: "tam-provisional-page", "aria-controls": cards.id,
      onchange: () => goToPage(Number(pageChoice.value) - 1)});
    // aria-disabled keeps keyboard focus stable when reaching the first/last page.
    const previous = h("button", {type: "button", class: "small", "aria-controls": cards.id,
      onclick: () => goToPage(page - 1)}, copy("Previous", "Zurück"));
    const next = h("button", {type: "button", class: "small", "aria-controls": cards.id,
      onclick: () => goToPage(page + 1)}, copy("Next", "Weiter"));
    const pages = h("nav", {class: "actions", hidden: true, "aria-label": copy("Local review pages", "Seiten der lokalen Checks")},
      previous, h("label", {for: "tam-provisional-page"}, copy("Page", "Seite")), pageChoice, next);
    const panel = h("section", {class: "tam-provisional", hidden: true},
      h("p", {id: "tam-provisional-explainer", class: "note"}, copy(
        "Choose a Tam review file on this device. The Studio reads it locally and checks its format only; it does not authenticate the file or verify scores. No calibration or performance at six or eight seats is claimed. Nothing is uploaded or saved automatically. The file stays in this open Finder while switching tabs. Closing the Finder, changing the deck scope, or clearing the review discards it.",
        "Wähle eine Tam-Prüfdatei auf diesem Gerät. Das Studio liest sie lokal und prüft nur das Format, nicht die Herkunft oder die Bewertung. Keine Kalibrierung und keine gemessene Leistung mit sechs oder acht Sitzen. Nichts wird hochgeladen oder automatisch gespeichert. Die Datei bleibt beim Tabwechsel nur in diesem offenen Finder. Schließen, ein Wechsel des Deckstands oder Entfernen verwirft den aktiven Check."
      )),
      h("div", {class: "actions"},
        h("label", {for: "tam-provisional-file"}, copy("Choose local JSON", "Lokale JSON-Datei wählen")), field, clear),
      h("p", {class: "note"}, copy(
        "Optional: keep one unencrypted copy in this browser profile at this Studio address. Saving replaces the previous copy. Restore or delete it explicitly; clearing browser data can remove it. Storage limits or settings may prevent saving. Keep your original JSON.",
        "Optional: eine unverschlüsselte Kopie in diesem Browserprofil unter dieser Studio-Adresse behalten. Speichern ersetzt die bisherige Kopie. Lade oder lösche sie ausdrücklich; das Löschen von Browserdaten kann sie entfernen. Speichergrenzen oder Einstellungen können das Speichern verhindern. Behalte deine Original-JSON."
      )),
      h("div", {class: "actions"}, remember, restore, forget), storageStatus,
      views, tierPanel, filters, status, pages, cards);

    let bound = null, ticket = 0, loaded = null, loadedText = null, page = 0, view = "search", selectedBand = null;
    let localById = new Map(), nameCounts = new Map(), bandRows = [], fileToken = null, visibleControls = new Map();
    function filtersChanged() {
      if (!recheck() || !loaded) return;
      page = 0;
      draw();
    }
    function changeView(nextView) {
      if (!recheck() || !loaded || view === nextView) return;
      view = nextView;
      page = 0;
      viewsState();
      draw();
    }
    function viewsState() {
      tierButton.setAttribute("aria-pressed", String(view === "tier"));
      searchButton.setAttribute("aria-pressed", String(view === "search"));
      tierPanel.hidden = view !== "tier";
      filters.hidden = view !== "search";
    }
    function selectBand(index) {
      if (!recheck() || !loaded || view !== "tier" || !bandRows[index + 1]?.length) return;
      selectedBand = index;
      page = 0;
      bandButtons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
      unbandedButton.setAttribute("aria-pressed", String(index === -1));
      draw();
    }
    let bandButtons = [];
    function renderBands() {
      const total = loaded.rows.length;
      bandSummary.textContent = copy(
        `${total} reviews in this file. Cards outside the file were not checked here; their count is unknown.`,
        `${total} Checks in dieser Datei. Karten außerhalb der Datei wurden hier nicht geprüft; ihre Anzahl ist unbekannt.`);
      bandButtons = [];
      bandList.replaceChildren(...bands.map(([low, high, en, de], index) => {
        const label = copy(en, de), num = bandRows[index + 1].length;
        const button = h("button", {type: "button", class: "small", disabled: !num,
          "aria-label": copy(`Show ${label}: ${num} reviews`, `${label} anzeigen: ${num} Checks`),
          "aria-controls": cards.id, "aria-pressed": String(index === selectedBand),
          onclick: () => selectBand(index)}, copy(`${num} reviews`, `${num} Checks`));
        bandButtons.push(button);
        return h("div", {class: "tam-local-band"}, h("h4", {}, `${label} · ${low}–${high}`), button);
      }));
      unbandedButton.hidden = !bandRows[0].length;
      unbandedButton.setAttribute("aria-pressed", String(selectedBand === -1));
      unbandedButton.textContent = copy(
        `Valid V1 scores off the v0.3R6 scale: ${bandRows[0].length}`,
        `Gültige V1-Punktzahlen außerhalb der v0.3R6-Skala: ${bandRows[0].length}`);
    }
    function currentRows() {
      if (view === "tier") return bandRows[selectedBand + 1] ?? [];
      if (lookup.value) return localById.has(lookup.value) ? [localById.get(lookup.value)] : [];
      const name = searchKey(nameFilter.value || ""), role = roleFilter.value;
      return name || role ? loaded.rows.filter(row => (!role || row.primary_role === role) &&
        (!name || searchKey(row.name).includes(name))) : loaded.rows;
    }
    function goToPage(index) {
      if (!recheck() || !loaded || (view === "search" && lookup.value)) return;
      const count = Math.ceil(currentRows().length / pageSize);
      if (Number.isInteger(index) && index >= 0 && index < count && index !== page) {
        page = index;
        draw();
      } else {
        pageChoice.value = String(page + 1);
      }
    }
    function reset() {
      ticket++;
      field.value = "";
      lookup.value = "";
      lookupRow.hidden = true;
      nameFilter.value = roleFilter.value = "";
      loaded = loadedText = null;
      page = 0;
      view = "search";
      selectedBand = null;
      localById = new Map();
      nameCounts = new Map();
      bandRows = [];
      bandButtons = [];
      fileToken = decision.reviewFile();
      visibleControls = new Map();
      bandSummary.textContent = "";
      bandList.replaceChildren();
      unbandedButton.hidden = true;
      unbandedButton.textContent = "";
      viewsState();
      views.hidden = filters.hidden = true;
      pages.hidden = true;
      pageChoice.replaceChildren();
      clear.hidden = remember.hidden = remember.disabled = true;
      storageStatus.textContent = "";
      status.textContent = "";
      cards.replaceChildren();
    }
    function recheck() {
      const visible = live() && !panel.hidden;
      const current = authority() ? contextKey(scope()) : null;
      const changed = bound !== current;
      const focused = panel.ownerDocument?.activeElement;
      if (visible && focused && ((current === null && [field, restore, forget].includes(focused)) ||
        (changed && ([clear, remember].includes(focused) || filters.contains(focused) || pages.contains(focused) ||
          cards.contains(focused) || views.contains(focused) || tierPanel.contains(focused))))) {
        // Restore focus before hiding a control or disabling the native file chooser blurs it.
        refocus();
      }
      if (changed) reset();
      bound = current;
      field.disabled = restore.disabled = forget.disabled = !visible || current === null;
      remember.disabled = !visible || current === null || loadedText === null;
      return visible && current !== null;
    }
    function open({focus = false} = {}) {
      if (!recheck()) return;
      if (loaded) draw();
      if (focus) field.focus();
    }

    function renderDetails(row, heading) {
      const name = h(heading, {});
      name.textContent = row.name;
      const reason = h("p", {lang: "de"});
      reason.textContent = row.note_de;
      const digest = h("code", {});
      digest.textContent = row.original_row_sha256;
      const oracle = h("code", {});
      oracle.textContent = row.oracle_id;
      return [name,
        h("p", {}, copy(...roles.get(row.primary_role)), " · ",
          copy(`Imported preliminary single-model opinion: ${row.score_0_100}/100`,
            `Importierte vorläufige Einzelmodell-Einschätzung: ${row.score_0_100}/100`)),
        reason,
        h("details", {}, h("summary", {}, copy("Evidence in this file", "Belege laut Datei")),
          h("p", {}, copy("The file marks the factual Oracle check PASS. The Studio did not verify it or the score. Table performance was not measured.",
            "Die Datei markiert die fachliche Oracle-Prüfung als bestanden. Das Studio hat weder die Prüfung noch die Punktzahl verifiziert. Tischleistung wurde nicht gemessen.")),
          h("p", {}, "Oracle ID: ", oracle),
          h("p", {}, copy("Original row SHA-256 (file metadata): ", "SHA-256 der Originalzeile (Dateiangabe): "), digest))];
    }
    function syncCompareControls() {
      for (const [id, {button, reason}] of visibleControls) {
        const state = decision.reviewState(fileToken, localById.get(id));
        const conflict = state === "identity_conflict";
        button.disabled = conflict || state === "stale";
        button.setAttribute("aria-pressed", String(state === "selected"));
        button.setAttribute("aria-disabled", String(button.disabled || state === "full"));
        reason.hidden = !conflict;
        reason.textContent = conflict ? copy(
          "Name conflict: this Oracle ID is pinned under a different name.",
          "Namenskonflikt: Diese Oracle-ID ist unter einem anderen Namen im Vergleich.") : "";
      }
    }
    function compareName(row) {
      return nameCounts.get(row.name) > 1 ? `${row.name} (Oracle ID: ${row.oracle_id})` : row.name;
    }
    decision.onChange(syncCompareControls);
    decision.onMatch(id => loaded && localById.has(id) ? {file:fileToken, row:localById.get(id), date:loaded.date} : null);
    function draw() {
      const query = view === "search" ? lookup.value : "";
      const matches = currentRows(), count = Math.ceil(matches.length / pageSize);
      const start = query ? 0 : page * pageSize, rows = matches.slice(start, start + pageSize);
      const invalid = query && !canonicalId(query);
      // Exact lookup may temporarily hide paging without changing the prior browse page.
      pages.hidden = Boolean(query) || count <= 1;
      if (!query) {
        if (pageChoice.children.length !== count) {
          pageChoice.replaceChildren(...Array.from({length: count}, (_, index) =>
            h("option", {value: String(index + 1)}, String(index + 1))));
        }
        pageChoice.value = String(page + 1);
        previous.setAttribute("aria-disabled", String(page === 0));
        next.setAttribute("aria-disabled", String(page + 1 === count));
      }
      visibleControls = new Map();
      cards.replaceChildren(...rows.map(row => {
        const button = h("button", {type: "button", class: "small",
          "aria-label": copy(`Compare ${compareName(row)}`, `${compareName(row)} vergleichen`),
          onclick: () => {
            if (recheck() && visibleControls.get(row.oracle_id)?.button === button && localById.get(row.oracle_id) === row)
              decision.toggleReview(fileToken, row, loaded.date);
          }}, copy("Compare", "Vergleichen"));
        const reason = h("span", {class: "note"});
        visibleControls.set(row.oracle_id, {button, reason});
        return h("li", {class: "tam-result"}, ...renderDetails(row, "strong"), button, reason);
      }));
      syncCompareControls();
      const evidence = copy(`${loaded.date} · not calibrated`, `${loaded.date} · nicht kalibriert`);
      const band = view === "tier" && selectedBand >= 0 ? bands[selectedBand] : null;
      const bandLabel = band ? `${copy(band[2], band[3])} · ${band[0]}–${band[1]} · `
        : view === "tier" ? copy("Off the v0.3R6 scale · ", "Außerhalb der v0.3R6-Skala · ") : "";
      const shown = invalid
        ? copy("Enter an exact lower-case Oracle ID.", "Gib eine exakte, kleingeschriebene Oracle-ID ein.")
        : !rows.length ? (query
          ? copy("No local review for this exact Oracle ID.", "Kein lokaler Check für diese exakte Oracle-ID.")
          : copy("No imported reviews match these filters.", "Keine importierten Checks passen zu diesen Filtern."))
        : query ? copy("Exact local match", "Exakter lokaler Treffer") : count === 1
          ? (view === "search" && matches.length === loaded.rows.length
            ? copy(`Loaded ${matches.length} local card judgments`, `${matches.length} lokale Kartenchecks geladen`)
            : copy(`${matches.length} matching imported reviews`, `${matches.length} passende importierte Checks`))
          : copy(`Showing ${start + 1}–${start + rows.length} of ${matches.length} local card judgments`,
            `Zeige ${start + 1}–${start + rows.length} von ${matches.length} lokalen Kartenchecks`);
      status.textContent = `${bandLabel}${shown} · ${evidence}`;
    }

    function showReview(item, text) {
      loaded = item;
      loadedText = text;
      localById = new Map(loaded.rows.map(row => [row.oracle_id, row]));
      bandRows = Array.from({length: bands.length + 1}, () => []);
      for (const row of loaded.rows) {
        nameCounts.set(row.name, (nameCounts.get(row.name) ?? 0) + 1);
        bandRows[bandIndex(row.score_0_100) + 1].push(row);
      }
      selectedBand = bandRows.findIndex((rows, index) => index > 0 && rows.length) - 1;
      if (selectedBand < 0) selectedBand = -1;
      renderBands();
      decision.bindReview(fileToken, localById, loaded.date);
      views.hidden = filters.hidden = lookupRow.hidden = false;
      clear.hidden = remember.hidden = remember.disabled = false;
      draw();
    }

    // Only the three explicitly initiated controls access browser storage.
    // The full validated file is a single key; a failed setItem must not clear the old copy.
    function rememberSnapshot() {
      if (!recheck() || loadedText === null) return;
      try {
        storage().setItem(snapshotKey, loadedText);
        storageStatus.textContent = copy(
          `Saved a local browser copy: ${loaded.rows.length} reviews · ${loaded.date}.`,
          `Lokale Browserkopie gespeichert: ${loaded.rows.length} Checks · ${loaded.date}.`);
      } catch {
        storageStatus.textContent = copy("Could not save the local review. Keep the original file.",
          "Der lokale Check konnte nicht gespeichert werden. Behalte die Originaldatei.");
      }
    }

    function restoreSnapshot() {
      if (!recheck()) return;
      let text;
      try {
        text = storage().getItem(snapshotKey);
      } catch {
        storageStatus.textContent = copy("Could not read the saved review.", "Der gespeicherte Check konnte nicht gelesen werden.");
        return;
      }
      if (text === null) {
        storageStatus.textContent = copy("No saved review in this browser.", "Kein gespeicherter Check in diesem Browser.");
        return;
      }
      let item;
      try {
        if (typeof text !== "string" || text.length > maxBytes || new TextEncoder().encode(text).byteLength > maxBytes) {
          throw formatError();
        }
        item = parse(text);
      } catch {
        storageStatus.textContent = copy("Invalid saved review. Load your original JSON or delete the saved copy.",
          "Ungültiger gespeicherter Check. Lade deine Original-JSON oder lösche die gespeicherte Kopie.");
        return;
      }
      // Restore succeeds only after validation. Invalidate any pending file read or old comparison.
      reset();
      if (!recheck()) return;
      showReview(item, text);
      storageStatus.textContent = copy(
        `Restored the saved local review: ${loaded.rows.length} reviews · ${loaded.date}.`,
        `Gespeicherten lokalen Check geladen: ${loaded.rows.length} Checks · ${loaded.date}.`);
    }

    function forgetSnapshot() {
      if (!recheck()) return;
      try {
        storage().removeItem(snapshotKey);
        storageStatus.textContent = copy("Saved review removed. The active view is unchanged.",
          "Gespeicherten Check entfernt. Die aktive Ansicht bleibt unverändert.");
      } catch {
        storageStatus.textContent = copy("Could not remove the saved review.", "Der gespeicherte Check konnte nicht entfernt werden.");
      }
    }

    async function load(files) {
      if (!recheck()) return;
      // Capture the File before reset clears the native FileList.
      const picked = files?.length === 1 ? files[0] : null;
      reset();
      if (!recheck() || !picked) return;
      const serial = ticket, scopeAtStart = bound;
      const stillCurrent = () => recheck() && serial === ticket && scopeAtStart === bound;
      const large = copy(`File too large (maximum ${maxMiB} MiB).`, `Datei zu groß (höchstens ${maxMiB} MiB).`);
      if (picked.size > maxBytes) { status.textContent = large; return; }
      clear.hidden = false;
      status.textContent = copy("Reading local file…", "Lokale Datei wird gelesen…");
      let text;
      try {
        const bytes = await picked.arrayBuffer();
        if (!stillCurrent()) return;
        if (bytes.byteLength > maxBytes) { reset(); status.textContent = large; return; }
        text = new TextDecoder("utf-8", {fatal: true}).decode(bytes);
      } catch {
        if (stillCurrent()) {
          reset();
          status.textContent = copy("The local file could not be read as UTF-8.", "Die lokale Datei ist nicht als UTF-8 lesbar.");
        }
        return;
      }
      try {
        showReview(parse(text), text);
      } catch (error) {
        reset();
        status.textContent = error?.message === "TOO_MANY_LOCAL_TAM_REVIEWS"
          ? copy(`Too many reviews (maximum ${maxRows}).`, `Zu viele Checks (höchstens ${maxRows}).`)
          : copy("This file is not the supported Tam review format.",
            "Diese Datei entspricht nicht dem unterstützten Tam-Prüfformat.");
      }
    }

    function suspend() {
      // Cancel pending byte reads and detach old row controls, not an already committed review.
      ticket++; field.value = ""; visibleControls = new Map(); cards.replaceChildren();
      if (!loaded) status.textContent = "";
    }
    return {panel, open, recheck, reset, suspend};
  }

  return {parse, mount, maxBytes};
})();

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
    previous?.decision?.close();
    previous?.roles?.clear();
    previous?.provisional?.reset();
    if (!previous?.panel.isConnected) return;
    (previous.trigger.isConnected ? previous.trigger
      : document.getElementById(previous.trigger.id || OPEN_ID))?.focus();
  }

  // The shared modal may have closed or been replaced, or the open deck may
  // have lost its sole Tam commander. A revoked finder never regains authority.
  function recheckScope(session = active) {
    if (!session || active !== session) return false;
    if (!session.panel.isConnected || session.modal.hidden) {
      session.decision?.close();
      session.roles?.clear();
      session.provisional?.reset();
      active = null;
      return false;
    }
    if (session.canOpen()) {
      session.discovery?.recheck();
      session.shortlist?.recheck();
      session.decision?.recheck();
      session.protection?.recheck();
      session.roles?.recheck();
      session.reference?.recheck();
      session.provisional?.recheck();
      session.updateVariantLabel();
      return true;
    }
    const hadFocus = session.panel.contains(document.activeElement);
    session.roles?.clear();
    session.decision?.close();
    session.provisional?.reset();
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
      : row.source === "imported_tam_evidence"
        ? copy("Imported TAM evidence", "Importierte TAM-Evidenz")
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
          const orderSources = typeof StudioTamDiscovery === "undefined"
            ? null : StudioTamDiscovery.evidenceSources(h, answer, null);
          if (answer.inclusion.length) body.append(h("ul", {"aria-label": copy("Inclusion evidence", "Inklusionsbelege")},
            ...answer.inclusion.map(item => h("li", {}, inclusionLine(item)))));
          if (orderSources) body.append(orderSources);
          else if (!answer.inclusion.length) body.append(h("p", {class: "note"}, copy(
            "No inclusion evidence recorded for this identity.", "Keine Inklusionsbelege für diese Kartenidentität erfasst.")));
          if (answer.limited) body.append(h("p", {class: "note"}, copy("Only part of the evidence was available.", "Nur ein Teil der Belege war verfügbar.")));
        } catch (_error) {
          if (live() && request === intent && body.isConnected) unknown();
        }
      },
    }, copy("Card evidence", "Kartenbelege"));
    return h("div", {}, toggle, body);
  }

  // The local reader owns canonical admission. This is only a consistency check
  // on its response, not an independent authorization of another source.
  function referenceOverlap(answer) {
    const day = value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
      Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value;
    if (typeof answer.current_complete !== "boolean" || !Array.isArray(answer.rows) ||
        !day(answer.catalog_date) || !day(answer.captured_on) ||
        ![null, 1, 2, 3, 4, 5].includes(answer.source_reported_bracket) ||
        answer.source_url !== "https://proxyscriptorium.com/blogs/deck-guides/how-to-play-tam-the-possibility-in-commander" ||
        typeof answer.canonical_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(answer.canonical_sha256)) return null;
    const ids = new Set();
    let commander = null, total = 0, shared = 0, known = 0;
    const main = [];
    for (const row of answer.rows) {
      const current = row?.current_quantity;
      if (typeof row?.name !== "string" || !row.name.trim() ||
          typeof row.oracle_id !== "string" || !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(row.oracle_id) ||
          ids.has(row.oracle_id) || !Number.isSafeInteger(row.quantity) || row.quantity < 1 ||
          !(current === null && !answer.current_complete || Number.isSafeInteger(current) && current >= 0)) return null;
      ids.add(row.oracle_id);
      if (row.zone === "commander") {
        if (commander || row.quantity !== 1 || current !== 1 || row.name !== TAM ||
            row.oracle_id !== "c92c7744-0c92-4a36-9ada-4ffca812009e") return null;
        commander = row;
      } else if (row.zone === "main") {
        total += row.quantity;
        if (current !== null) {
          known += current;
          shared += Math.min(row.quantity, current);
        }
        main.push(row);
      } else return null;
    }
    if (!commander || total !== 99 || (answer.current_complete && known > 99)) return null;
    // The complete current main has 99 resolved copies, including those not
    // named in this response. Do not fetch or expose those other identities.
    return {shared, main};
  }

  function referenceExplorer({h, api, scope}) {
    const status = h("p", {role: "status", "aria-live": "polite"});
    const body = h("div", {});
    const details = h("details", {class: "tam-evidence", id: "tam-reference-explorer"},
      h("summary", {}, copy("Reference deck", "Referenzdeck")), status, body);
    const fields = ["deck_id", "branch", "revision_id", "draft_stamp"];
    let active = null;
    const matches = (left, right) => left && right && fields.every(key => left[key] === right[key]);
    const current = ticket => active === ticket && details.open && details.isConnected &&
      matches(ticket, scope()) && ticket.epoch === scope()?.epoch;
    const clear = () => { active = null; status.textContent = ""; body.replaceChildren(); };
    const unavailable = () => copy("The attested reference is unavailable for this catalog or list.",
      "Die attestierte Referenz ist für diesen Katalog oder Listenstand nicht verfügbar.");
    details.addEventListener("toggle", async () => {
      if (!details.open) { clear(); return; }
      clear();
      const before = scope();
      if (!before) { status.textContent = unavailable(); return; }
      const ticket = {...before};
      active = ticket;
      status.textContent = copy("Checking the reference and local catalog…", "Referenz und lokaler Katalog werden geprüft …");
      try {
        const answer = await api("/api/tam/reference?" + new URLSearchParams(fields.map(key => [key, ticket[key]])));
        if (!current(ticket)) return;
        const overlap = matches(ticket, answer.scope) && referenceOverlap(answer);
        if (!overlap) { status.textContent = unavailable(); return; }
        const {shared, main} = overlap;
        const complete = answer.current_complete;
        const bracket = answer.source_reported_bracket == null ? copy("Bracket unknown", "Bracket unbekannt") : copy(
          `Source-reported Bracket ${answer.source_reported_bracket}`, `Bracket ${answer.source_reported_bracket} laut Quelle`);
        status.textContent = copy(`Catalog ${answer.catalog_date} · Captured ${answer.captured_on}`,
          `Katalog ${answer.catalog_date} · Erfasst ${answer.captured_on}`) + " · " + bracket;
        const summary = complete ? copy(
          `Shared: ${shared}/99 · Current only: ${99 - shared} · Reference only: ${99 - shared}`,
          `Gemeinsam: ${shared}/99 · Nur aktuell: ${99 - shared} · Nur in der Referenz: ${99 - shared}`)
          : copy(`At least ${shared}/99 shared. The current list is incomplete. Only known copies are counted.`,
            `Mindestens ${shared}/99 gemeinsam. Die aktuelle Liste ist unvollständig. Nur bekannte Kopien zählen.`);
        const count = n => complete ? String(n) : n ? "≥" + n : copy("Unknown", "Unbekannt");
        const delta = n => n > 0 ? "+" + n : n < 0 ? "−" + (-n) : "0";
        body.replaceChildren(
          h("p", {}, h("a", {href: answer.source_url, target: "_blank", rel: "noopener noreferrer"},
            "Proxy Scriptorium"), " · ", copy("No measurement for 6–8 players", "Keine Messung für 6–8 Spieler")),
          h("p", {class: "note"}, copy("Canonical list", "Kanonische Liste"), " · ",
            h("code", {title: answer.canonical_sha256}, answer.canonical_sha256.slice(0, 12))),
          h("p", {}, "Commander: " + TAM + " · 1/1"),
          h("p", {}, summary),
          h("div", {class: "table-wrap"}, h("table", {},
            h("caption", {}, copy("Reference cards · main deck copies", "Referenzkarten · Kopien im Hauptdeck")),
            h("thead", {}, h("tr", {}, h("th", {scope: "col"}, copy("Card", "Karte")),
              h("th", {scope: "col"}, copy("Reference", "Referenz")),
              h("th", {scope: "col"}, copy("Current", "Aktuell")),
              ...(complete ? [h("th", {scope: "col"}, copy("Current − reference", "Aktuell − Referenz"))] : []))),
            h("tbody", {}, ...main.map(row => h("tr", {"data-oracle-id": row.oracle_id},
              h("th", {scope: "row"}, row.name), h("td", {}, String(row.quantity)),
              h("td", {}, count(row.current_quantity)),
              ...(complete ? [h("td", {}, delta(row.current_quantity - row.quantity))] : [])))))));
      } catch (error) {
        if (!current(ticket)) return;
        if (error?.status === 503 && [
          "invalid_catalog_printing_id", "catalog_printing_conflict", "catalog_snapshot_mismatch",
          "catalog_snapshot_incomplete", "catalog_projection_mismatch",
        ].includes(error.detail)) {
          status.textContent = copy(
            "Reference unavailable. The local catalog could not be verified. Check the full Oracle snapshot (2026-12-07), then reopen this section. Your deck was not changed.",
            "Referenz nicht verfügbar. Der lokale Katalog konnte nicht bestätigt werden. Prüfe den vollständigen Oracle-Katalog (2026-12-07) und öffne diesen Abschnitt erneut. Dein Deck wurde nicht geändert.");
        } else if (error?.status === 409) {
          status.textContent = copy(
            "Reference unavailable for this revision. Check the current deck revision, then reopen this section.",
            "Referenz für diese Version nicht verfügbar. Prüfe die aktuelle Deckversion und öffne diesen Abschnitt erneut.");
        } else status.textContent = unavailable();
      }
    });
    return {details, recheck() {
      if (active && !current(active)) { clear(); details.open = false; }
    }};
  }

  function open({h, api, modal, box, closeModal, canOpen, evidenceScope, shortlistScope, addToDraft, focusAfterRevocation}, trigger, initialView) {
    const title = h("h2", {id: "tam-ability-title", tabIndex: -1},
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
      h, api, copy, scope: shortlistScope, live: catalogVisible, addToDraft,
      compareCard: typeof StudioTamDiscovery !== "undefined" ? async (card, before, stillSelected, extras) => {
        if (!decision?.recheck() || !stillSelected()) return;
        const ticket = decision.ticket(), pinStillCurrent = decision.requestFor(card.oracle_id);
        const {epoch, ...target} = before;
        const detail = await api("/api/tam/discovery?" + new URLSearchParams({...target, oracle_id: card.oracle_id}));
        if (!stillSelected() || !decision.recheck() || !pinStillCurrent()) return;
        if (detail?.oracle_id !== card.oracle_id || !decision.add(detail, ticket, stillSelected, extras)) {
          throw new Error("comparison unavailable");
        }
      } : null,
      draftAdded: name => {
        if (!finderLive()) return;
        draftStatus.textContent = copy(`${name} added to this draft. No revision saved.`,
          `${name} zum Entwurf hinzugefügt. Kein Stand gespeichert.`);
        updateVariantLabel();
        decision?.recheck();
        if (activeView === "discovery") discovery?.refresh();
      },
    }) : null;
    let activeView = initialView;
    const finderLive = () => active === session && session.panel.isConnected && !session.modal.hidden;
    function comparisonVisible() { return finderLive() && activeView !== "deck-check"; }
    function catalogVisible() { return comparisonVisible() && activeView !== "provisional"; }
    const decision = shortlist && typeof StudioTamDiscovery !== "undefined" ? StudioTamDecision.mount({
      h, copy, scope: shortlistScope, live: finderLive, visible: comparisonVisible, refocus: () => title.focus(),
      paymentVisible: () => finderLive() && !["provisional", "rating-import"].includes(activeView),
      pinsChanged: shortlist.recheck, catalogActions: catalogVisible,
      openDraftAction: (oracle_id, name, anchor, selected, hydrate) => shortlist.openCard({oracle_id, name}, anchor, selected, hydrate),
    }) : null;
    const checking = () => finderLive() && activeView === "deck-check";
    const roles = shortlist && typeof StudioTamDraftRoles !== "undefined" ? StudioTamDraftRoles.mount({
      h, api, copy, scope: shortlistScope, live: checking,
    }) : null;
    const protection = shortlist && typeof StudioTamProtection !== "undefined" ? StudioTamProtection.mount({
      h, api, copy, scope: () => roles && !checking() ? null : shortlistScope(),
      live: () => roles ? checking() : finderLive() && activeView !== "provisional",
    }) : null;
    const reference = roles ? referenceExplorer({h, api, scope: () => checking() ? shortlistScope() : null}) : null;
    const deckCheck = roles ? h("section", {}, protection?.tray, roles.panel, reference?.details) : null;
    const discovery = shortlist && typeof StudioTamDiscovery !== "undefined" ? StudioTamDiscovery.mount({
      h, api, scope: shortlistScope,
      live: () => finderLive() && activeView === "discovery",
      selectionChanged: () => shortlist.recheck(),
      cardActions: (item, authorized) => h("div", {class: "actions"},
        decision?.action(item, authorized), shortlist.cardAction(item, authorized)),
    }) : null;
    let provisionalTab = null;
    const provisional = discovery && typeof StudioTamProvisional !== "undefined" ? StudioTamProvisional.mount({
      h, copy, scope: shortlistScope,
      live: () => finderLive() && activeView === "provisional" && canOpen(),
      refocus: () => (provisionalTab ?? title).focus(), decision,
      authority: () => finderLive() && canOpen(),
    }) : null;
    const ratingImport = discovery && typeof StudioRatingImport !== "undefined" ?
      StudioRatingImport.mount({h, copy, live: () => finderLive() && activeView === "rating-import"}) : null;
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
        ...(provisional ? [["provisional", provisional.panel, copy("Local ratings", "Lokale Bewertungen")]] : []),
        ...(ratingImport ? [["rating-import", ratingImport.panel, copy("Model judgments", "Modellurteile")]] : []),
        ...(deckCheck ? [["deck-check", deckCheck, copy("Check deck", "Deck prüfen")]] : []),
      ]) {
        const tab = h("button", {type: "button", class: "small", role: "tab",
          id: "tam-view-" + view, "aria-controls": "tam-panel-" + view,
          onclick: () => selectView(view)}, text);
        body.id = "tam-panel-" + view;
        body.setAttribute("role", "tabpanel");
        body.setAttribute("aria-labelledby", tab.id);
        tabButtons.push(tab);
        if (view === "provisional") provisionalTab = tab;
        tabs.append(tab);
      }
      tabs.addEventListener("keydown", event => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const count = tabButtons.length;
        const offset = event.key === "ArrowLeft" ? -1 : 1;
        const focusedIndex = tabButtons.indexOf(document.activeElement);
        const index = event.key === "Home" ? 0 : event.key === "End" ? count - 1 :
          (focusedIndex + offset + count) % count;
        tabButtons.forEach((tab, position) => { tab.tabIndex = position === index ? 0 : -1; });
        tabButtons[index].focus();
      });
    }
    const variantLabel = h("p", {class: "tam-variant muted", hidden: true});
    const abilityShortlistSlot = h("div", {class: "tam-shortlist-slot"}, shortlist?.section);
    const decisionSlot = h("div", {}, decision?.tray, deckCheck ? null : protection?.tray);
    const panel = h("section", {class: "tam-finder-shell", role: "dialog", "aria-modal": "true", "aria-labelledby": title.id},
      h("header", {class: "tam-finder-head"},
        h("div", {}, title, variantLabel,
          discovery ? h("a", {href: "curated_view/index.html", target: "_blank", rel: "noopener noreferrer"},
            copy("Local research · read only ↗", "Lokale Forschung · nur lesen ↗")) : null,
          discovery ? " · " : null,
          discovery ? h("a", {href: "theme_sources.html#tam", target: "_blank", rel: "noopener noreferrer"},
            copy("Deck ideas · sources ↗", "Deckideen · Quellen ↗")) : null),
        h("div", {class: "tam-finder-actions"}, shortlist?.opener, close)),
      tabs, draftStatus, decision?.payment, decisionSlot, abilityShortlistSlot, abilities, discovery?.panel, deckCheck, provisional?.panel, ratingImport?.panel);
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
      shortlist, discovery, decision, protection, roles, reference, provisional, updateVariantLabel};
    active = session;

    function selectView(view, focusContent = false) {
      if (!recheckScope(session)) return;
      if (activeView !== view) {
        shortlist?.close();
        if (activeView === "provisional") provisional?.suspend();
      }
      activeView = view;
      panel.setAttribute("data-tam-view", view);
      const local = view === "provisional", reviewing = view === "deck-check", rating = view === "rating-import";
      title.textContent = local ? copy("Tam local card reviews", "Lokale Tam-Kartenchecks")
        : rating ? copy("Model judgments", "Modellurteile")
        : reviewing ? copy("Check Tam deck", "Tam-Deck prüfen")
          : view === "discovery" ? copy("Tam card picker", "Tams Kartenauswahl")
          : copy("Find Planeswalker abilities", "Planeswalker-Fähigkeiten finden");
      if (shortlist) shortlist.opener.hidden = local || reviewing;
      if (protection && !deckCheck) protection.tray.hidden = local;
      decisionSlot.hidden = decisionSlot.inert = reviewing;
      if (decision?.payment) decision.payment.hidden = local || rating;
      abilityShortlistSlot.hidden = local || reviewing;
      if (deckCheck) deckCheck.hidden = !reviewing;
      roles?.recheck();
      protection?.recheck();
      reference?.recheck();
      if (provisional) provisional.panel.hidden = !local;
      if (ratingImport) ratingImport.panel.hidden = !rating;
      if (discovery) {
        const slot = view === "discovery" ? discovery.shortlistSlot : abilityShortlistSlot;
        if (shortlist.section.parentElement !== slot) slot.append(shortlist.section);
        abilities.hidden = view !== "abilities";
        discovery.panel.hidden = view !== "discovery";
        tabButtons.forEach(tab => {
          const selected = tab.id === "tam-view-" + view;
          tab.setAttribute("aria-selected", String(selected));
          tab.tabIndex = selected ? 0 : -1;
        });
      }
      if (local) provisional?.open({focus: focusContent});
      else if (reviewing) { if (focusContent) title.focus(); }
      else if (rating) { if (focusContent) title.focus(); }
      else if (view === "discovery" && discovery) discovery.open({focus: focusContent});
      else {
        if (focusContent) phrase.focus();
        load(0);
      }
    }

    // Focus stays in this dialog; the shared BUILD modal still closes on Escape or backdrop.
    panel.addEventListener("keydown", event => {
      if (event.key !== "Tab") return;
      const controls = Array.from(panel.querySelectorAll(discovery
        ? "input, select, button:not([disabled]), a[href], summary, .tam-role-table-frame"
        : "input, select, button:not([disabled])"
      )).filter(control => {
        if (control.disabled || control.closest?.("[hidden]") || control.getAttribute?.("tabindex") === "-1" ||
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

  return {eligible, control, closed, recheckScope, referenceExplorer};
})();
