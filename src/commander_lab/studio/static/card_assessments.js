/* #2108. Browse evidence, never turn working H or deck inclusion into a live rank. */
"use strict";

const AssessmentBoard = (() => {
  const decks = Object.freeze({ tam: "Tam, the Possibility", chulane: "Chulane, Teller of Tales" });
  const sha = "0599ab7f33eb4e138f42bf11eabaa8bc1722feb4ee3257520ae14afdfcad229f";
  const lanes = {
    all: () => true,
    land: r => r.land === true,
    nonland: r => r.land === false,
    mana: r => /\bmana\b|ramp|fixing|acceleration|mana source/i.test(r.role),
    draw: r => /draw|card advantage|cantrip|karten(vorteil|ziehen)/i.test(r.role),
    walker: r => /\bplaneswalker\b/i.test(r.facts?.type || "") ||
      r.facts?.keywords?.includes("Proliferate") || /walker|superfriends|proliferat|loyalty/i.test(r.role),
    interact: r => /interaction|removal|wipe|counterspell|bounce|protection|exile|sweep|board clear|disrupt/i.test(r.role),
    landfall: r => r.facts?.keywords?.includes("Landfall") || /landfall|extra land/i.test(r.role),
  };
  const pageSize = 40;
  const numberOf = n => Number.isInteger(n) && n >= 0 && n <= 100 && n % 5 === 0;
  const range = r => numberOf(r.h) ? String(15 * Math.floor(r.h / 15)) : "none";
  const shortRange = min => min + "–" + (Number(min) + 10);
  const byName = (a, b) => a.name.localeCompare(b.name, "en") || a.id.localeCompare(b.id);
  function project(raw, deck) {
    if (!Object.hasOwn(decks, deck) || raw.deck !== deck || raw.commander !== decks[deck] ||
        raw.players !== 6 || raw.bracket !== 3 || raw.snapshot !== sha || raw.evidence_only !== true) throw Error("scope");
    const scores = Object.entries(raw.scores);
    const heldId = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412";
    const context = raw.context;
    const decorate = (id, row) => {
      const owned = context?.inventory?.[id];
      const facts = context?.facts?.[id];
      return {id, ...row, owned: owned?.name === row.name ? owned : null,
        facts, observations: context?.inclusion?.[id]};
    };
    const catalog = scores.map(([id, row]) => {
      const hold = deck === "chulane" && id === heldId;
      if ((hold ? row.h !== null || row.status !== "hold"
          : !numberOf(row.h) || !["single", "reviewed"].includes(row.status)) ||
          typeof row.land !== "boolean" || typeof row.reason !== "string" ||
          typeof row.name !== "string" || typeof row.role !== "string" ||
          !["rc2","partial1","partial2"].includes(row.version)) throw Error("row");
      return decorate(id, row);
    }).sort(byName);
    if (catalog.length !== (deck === "tam" ? 1649 : 5660) ||
        catalog.filter(row => row.status === "reviewed").length !== (deck === "tam" ? 692 : 620) ||
        catalog.filter(row => row.status === "hold").length !== (deck === "tam" ? 0 : 1)) throw Error("coverage");
    const owned = catalog.filter(row => row.owned?.owned === true);
    for (const [id, local] of Object.entries(context?.inventory || {})) {
      if (local.owned === true && !Object.hasOwn(raw.scores, id)) {
        owned.push(decorate(id, {name: local.name, role: "", status: "unrated", h: null,
          land: local.type ? /\bLand\b/.test(local.type) : null}));
      }
    }
    const available = deck === "tam" && raw.control_status === "historical_c4_exposure";
    const panels = available ? Object.entries(raw.controls || {}).map(([id,row]) => {
      if (Object.hasOwn(raw.scores, id) || !["C3", "C4"].includes(row.panel)) throw Error("overlap");
      return decorate(id, {name: row.name, panel: row.panel, band: row.band, status: row.band ? "observed" : "disputed",
        h: null, role: "", land: true});
    }).sort(byName) : [];
    if (available && (panels.length !== 24 || panels.filter(p => p.panel === "C3").length !== 12 ||
      panels.filter(p => !p.band).length !== 1 ||
      !panels.some(p => p.name === "Blooming Marsh" && p.panel === "C4") ||
      !panels.some(p => p.name === "Sunscorched Divide" && !p.band))) throw Error("history");
    return {catalog, owned: owned.sort(byName), panels, unresolved: context?.unresolved};
  }
  function filter(rows, query, lane, status, band) {
    const term = query.trim().toLocaleLowerCase();
    const matches = rows.filter(r => (status === "all" || status === r.status) && lanes[lane](r) &&
      (band === "all" || range(r) === band) &&
      (!term || [r.name, r.role, r.facts?.type, ...(r.facts?.keywords || [])].some(s => s?.toLocaleLowerCase().includes(term))));
    // A card name takes priority over an incidental role match. No H sort.
    const exact = term && matches.findIndex(r => r.name.toLocaleLowerCase() === term);
    if (exact > 0) matches.unshift(matches.splice(exact, 1)[0]);
    return matches;
  }
  function inclusion(obs) {
    return Number.isInteger(obs?.n) && Number.isInteger(obs.total) && obs.n >= 0 &&
      obs.total > 0 && obs.n <= obs.total ? obs : null;
  }
  function imageURL(url) {
    if (!url) return "";
    try {
      const u = new URL(url);
      return u.origin === "https://cards.scryfall.io" && u.protocol === "https:" &&
        !u.username && !u.password && u.pathname !== "/" ? u.href : "";
    } catch { return ""; }
  }
  function returnRow(data, url, deck) {
    const hash = new URLSearchParams(url.hash.slice(1));
    const id = hash.get("focus");
    if (!id || hash.size !== 1 || url.searchParams.size !== 1 ||
        url.searchParams.get("commander") !== decks[deck]) return null;
    for (const group of ["catalog", "panels", "owned"]) {
      const index = data[group].findIndex(row => row.id === id);
      if (index >= 0) return {group, index};
    }
    return null;
  }
  return {decks, project, filter, range, shortRange, inclusion, imageURL, pageSize, returnRow};
})();
if (typeof module !== "undefined" && module.exports) module.exports = AssessmentBoard;

if (typeof document !== "undefined") (() => {
  const A = AssessmentBoard, h = StudioUI.el, t = StudioLocale.text;
  const by = id => document.getElementById(id);
  const fmt = n => n.toLocaleString(StudioLocale.language);
  const deck = Object.keys(A.decks).find(k => A.decks[k] === StudioCommander.current);
  const query = "?commander=" + encodeURIComponent(StudioCommander.current);
  const button = (label, run, opts = {}) => h("button", {type:"button", onclick: run, ...opts}, label);
  const tag = (text, cls = "dim") => h("span", {class: cls}, text);
  const active = v => String(v);
  const lookup = {"rc2": "RC2", partial1:"Partial V1", partial2:"Partial V2"};
  const labels = {
    reviewed: t("Reviewed", "Gegengeprüft"), single: t("Single reading", "Einzelurteil"),
    hold: "HOLD", unrated: t("Not assessed", "Ohne Bewertung"),
    observed: t("Same band", "Gleiches Band"), disputed: t("Disagreement", "Abweichung"),
  };
  const laneNames = {all: t("All roles", "Alle Funktionen"), land: t("Lands", "Länder"),
    nonland:t("Nonlands", "Nichtländer"), mana:t("Ramp & mana", "Ramp & Mana"),
    draw:t("Card advantage", "Kartenvorteil"), walker:"Planeswalker / Proliferate",
    interact:t("Interaction", "Interaktion"),landfall:"Landfall"};
  const slots = ["90","75","60","45","30","15","0"];
  let data, set = "catalog", chosen = null, pinned = null, page = 0, band = "all", loadId = 0;
  function switchLinks() {
    by("switch").replaceChildren(...Object.entries(A.decks).map(([k,name]) =>
      h("a", {href:"card_assessments.html?commander=" + encodeURIComponent(name),
        "aria-current": deck === k ? "page" : null}, name.split(",")[0])));
    by("usage").href = "tierliste.html" + query;
    for (const link of document.querySelectorAll("#areas a, #brand .logo")) {
      if (link.getAttribute("href") === "tierliste.html") link.setAttribute("aria-current", "page");
      const target = new URL(link.href);
      target.searchParams.set("commander", StudioCommander.current);
      link.href = target.href;
    }
  }
  function coverage() {
    const metric = (n, name) => h("span", {}, h("strong",{},n), name);
    const count = key => fmt(data.catalog.filter(r => r.status === key).length);
    const missing = data.owned.filter(r => r.status === "unrated").length;
    by("metrics").replaceChildren(metric(fmt(data.catalog.length),t("Catalog", "Katalog")),
      metric(count("reviewed"),labels.reviewed), metric(count("single"),t("Single readings","Einzelurteile")),
      metric(count("hold"),"HOLD"),metric(data.unresolved == null ? "–" : fmt(missing) + " / " + fmt(data.owned.length),
        t("Owned without record", "Im Bestand ohne Eintrag")));
  }
  function switchSource(next) {
    set = next;
    pinned = null;
    const tabs = {catalog: t("Judgments", "Bewertungen"), owned: t("My collection", "Meine Sammlung")};
    if (deck === "tam") tabs.panels = t("Land check · history", "Ländercheck · Verlauf");
    const panel = set === "panels";
    by("sources").replaceChildren(...Object.entries(tabs).map(([k,label]) =>
      button(label, () => { switchSource(k); by("sources").querySelector('[aria-pressed=true]').focus(); },
        {"aria-pressed":active(k===set), "data-set": k})));
    const note = [];
    if (panel && data.panels.length) {
      note.push(t("Historical only · C3: 12/12, C4: 11/12 pairs in the same band and ≤5 apart. C4 includes a previously exposed case (Blooming Marsh). Neither panel grants live ranks.",
        "Nur Verlauf · C3: 12/12, C4: 11/12 Paare im selben Band und höchstens 5 Punkte auseinander. Blooming Marsh war vor C4 bekannt. Kein Panel gibt Ränge frei."));
    } else if (panel) {
      note.push(t("Historical data unavailable.", "Verlaufsdaten fehlen."));
    } else if (data.unresolved == null) {
      note.push(t("Collection unavailable. Ownership is unknown.", "Sammlung nicht verfügbar. Besitz unbekannt."));
    } else if (data.unresolved > 0) {
      note.push(t("Unresolved collection entries: ", "Nicht zuordenbare Bestandszeilen: ") + fmt(data.unresolved));
    }
    by("notice").textContent = note.join(" ");
    by("role-info").hidden = true;
    by("band-strip").hidden = by("lane").hidden = panel;
    const stages = panel ? ["observed","disputed"] : ["reviewed","single",...(deck === "chulane" ? ["hold"] : []),...(set === "owned" ? ["unrated"] : [])];
    by("stage").replaceChildren(new Option(t("All statuses","Alle Prüfstände"),"all"),
      ...stages.map(k => new Option(labels[k],k)));
    reset();
  }
  function reset() {
    by("find").value = "";
    by("lane").value = by("stage").value = band = "all";
    render(true);
  }
  function bands(rows) {
    const strip = by("band-strip");
    if (strip.hidden) return;
    const counts = {};
    for (const row of rows) counts[A.range(row)] = (counts[A.range(row)] || 0) + 1;
    strip.replaceChildren(...["all",...slots].map(k => {
      const label = k === "all" ? t("Any H", "Alle Werte") : "H " + A.shortRange(k);
      const n = k === "all" ? rows.length : counts[k] || 0;
      return button([h("strong", {}, label),tag(fmt(n) + (n === 1 ? t(" card"," Karte") : t(" cards", " Karten")))],
        () => {
          band = k === band ? "all" : k;
          render(true);
          strip.querySelector('[data-band="' + k + '"]').focus();
        }, {class:"band", "aria-pressed":active(k===band), "data-band":k});
    }));
  }
  function emptyReason() {
    if (set === "owned" && data.unresolved == null) return t("No verified inventory. The catalog is independent of it.", "Kein geprüfter Bestand. Der Katalog funktioniert unabhängig davon.");
    if (set === "panels" && !data.panels.length) return t("The panel record could not be verified.", "Der Panelnachweis konnte nicht geprüft werden.");
    return t("No matches. A missing rating does not mean a weak card.", "Keine Treffer. Eine fehlende Bewertung bedeutet nicht, dass die Karte schwach ist.");
  }
  function value(row) {
    if (row.panel) return row.band?.replace("-", "–") || "≠";
    if (row.h != null) return "H " + row.h;
    return row.status === "hold" ? "HOLD" : "–";
  }
  function render(restart = false) {
    if (!data) return;
    if (restart) page = 0;
    by("role-info").hidden = by("lane").value === "all" || set === "panels";
    const rows = A.filter(data[set], by("find").value, by("lane").value, by("stage").value, "all");
    bands(rows);
    const visible = rows.filter(r => band === "all" || A.range(r) === band);
    const pages = Math.ceil(visible.length / A.pageSize);
    const slice = visible.slice(page * A.pageSize, (page + 1) * A.pageSize);
    chosen = slice[0] || null;
    const noProfile = (set === "owned" && data.unresolved == null) || (set === "panels" && !data.panels.length);
    const order = by("find").value.trim() ? t(" · exact name first", " · exakter Name zuerst") : t(" · by name", " · nach Name");
    by("counter").textContent = noProfile ? t("Unavailable", "Nicht verfügbar") : fmt(visible.length) + " / " + fmt(data[set].length) + order;
    by("band-strip").hidden = set === "panels" || noProfile;
    by("page").textContent = pages ? (page + 1) + " / " + pages : "–";
    by("prev").disabled = page === 0;
    by("next").disabled = page + 1 >= pages;
    const parent = by("results");
    const items = slice.map(row => button([
      h("strong", {}, value(row)),
      h("span",{class:"topic"},h("b",{},row.name), tag(row.role || row.panel || row.facts?.type || "–","role")),
      h("span",{class:"badge-line"},labels[row.status], row.owned?.owned ? tag(t("Owned","Im Bestand"),"mine") : null)
    ], e => {
      chosen = row;
      for (const item of parent.querySelectorAll("button")) item.setAttribute("aria-current",active(item === e.currentTarget));
      inspector();
    },{class:"result", "aria-current":active(chosen === row), "aria-controls":"inspector"}));
    if (!slice.length) items.push(h("div",{class:"empty"}, h("p",{},emptyReason()),
      button(t("Show full catalog","Ganzen Katalog anzeigen"),() => {switchSource("catalog"); by("find").focus();})));
    parent.replaceChildren(...items);
    parent.scrollTop = 0;
    inspector();
  }
  function art(row) {
    const frame = h("div",{class:"frame"});
    const faces = [A.imageURL(row.facts?.front), A.imageURL(row.facts?.back)];
    let side = 0, token = 0;
    const flip = button("", () => { side = 1 - side; paint(); }, {hidden: !faces[1]});
    const retry = button(t("Retry","Erneut laden"),paint,{hidden:true});
    function paint() {
      const id = ++token;
      flip.textContent = side ? t("Front","Vorderseite") : t("Back","Rückseite");
      retry.hidden = true;
      const fail = () => {
        if (id !== token) return;
        retry.hidden = !faces[side];
        frame.replaceChildren(h("div",{class:"no-image"},tag(side ? t("Back","Rückseite") : t("Front","Vorderseite"),"eyebrow"),
          h("strong",{},faces[side] ? t("Image not loaded","Bild nicht geladen") : t("No image data","Keine Bilddaten"))));
        if (document.activeElement === retry && retry.hidden) flip.focus();
      };
      if (!faces[side]) { fail(); return; }
      const pic = h("img",{loading:"lazy",alt: row.name + " " + (side ? t("back","Rückseite") : t("front","Vorderseite")),
        referrerPolicy:"no-referrer",onerror:fail});
      frame.replaceChildren(pic);
      pic.src = faces[side];
    }
    paint();
    return h("div",{class:"art"},frame,h("div",{class:"image-buttons"},flip,retry));
  }
  function usage(row) {
    const cells = ["B3","B4","B5"].map(k => {
      const obs = A.inclusion(row.observations?.[k]);
      return h("div",{},h("b",{},k),obs ? [
        h("div",{class:"obs"},h("span",{},fmt(obs.n) + " / " + fmt(obs.total)),
          tag(StudioUI.pct(obs.n / obs.total,1),"pct")),
        h("progress",{max:obs.total,value:obs.n,"aria-label": k + " EDHREC"}),
        tag(obs.date || t("Date unknown","Stand unbekannt")),
        obs.total < 20 ? tag(t("Small sample","Kleine Stichprobe"),"thin") : null
      ] : tag(t("No count","Keine Zählung")));
    });
    return h("section",{class:"stat-block"},h("strong",{},t("Inclusion · EDHREC","Nutzung · EDHREC")),
      h("div",{class:"inclusions"},cells),
      tag(t("General commander lists, not strategy-specific. No count is not zero.",
        "Allgemeine Commander-Listen, nicht nach Spielplan gefiltert. Fehlende Daten sind keine Null.")));
  }
  function profile(row, fixed) {
    const panel = row.panel;
    const owned = row.owned;
    const owner = !owned ? t("Ownership unknown","Besitz unbekannt") : owned.owned
      ? t("Owned · at least ","Im Bestand · mindestens ") + fmt(owned.free) + t(" free"," frei")
      : t("Not owned","Nicht im Bestand");
    const uncertainty = panel ? t("Diagnostic only","Nur Diagnose") : lookup[row.version] || t("No judgment","Kein Urteil");
    const action = button(fixed ? t("Unpin","Lösen") : t("Pin for comparison","Zum Vergleich anheften"), () => {
      pinned = fixed ? null : row;
      inspector();
      by("find").focus();
    }, {class:fixed ? "" : "primary"});
    const reason = panel
      ? (row.band ? t("Both readings were in this range. No average or new H.", "Beide Bewertungen lagen in diesem Bereich. Kein Mittelwert und kein neues H.")
        : t("40 vs 50: the reviewers disagreed. No common range.", "40 gegenüber 50: Die Bewertungen weichen ab. Kein gemeinsamer Bereich."))
      : row.reason || t("No judgment in this snapshot for this commander.", "Für diesen Commander liegt im Datenstand kein Urteil vor.");
    const detail = h("div",{},tag((fixed ? t("Pinned · ","Angeheftet · ") : "") + (panel ? panel + " · TAM · " : "") + uncertainty, "eyebrow"),
      h("h3",{},row.name),tag([row.facts?.mana, row.facts?.type, ...(row.facts?.keywords || [])].filter(Boolean).join(" · ")),
      h("div",{class:"title-line"},tag((panel && row.band ? t("Observed H range ","Beobachteter H-Bereich ") : "") + value(row), "working-value"),
        tag(labels[row.status],"status-tag"),tag(owner,owned?.owned ? "mine" : "dim")),
      row.role && h("h4",{},t("Role · assessment","Funktion · Bewertung")),row.role && h("b",{},row.role),
      h("h4",{},panel ? t("Historical pair","Historischer Vergleich") : t("Assessment","Einschätzung")),h("p",{},reason),
      row.limit ? [h("h4",{},t("Limits","Einschränkungen")),h("p",{},row.limit)] : null,
      panel === "C4" ? h("p",{class:"caution"}, t("C4 not eligible: prior exposure in #2358.", "C4 nicht freigabefähig: Vorbefassung in #2358.")) : null,
      h("div",{class:"actions"},action,owned?.owned ? h("a",{href:"tierliste.html" + query + "#inspect=" + encodeURIComponent(owned.card_id) + "&oracle=" + encodeURIComponent(row.id),
        // Browser Back and explicit Close restore this card from fresh scoped evidence.
        onclick:() => history.replaceState(history.state, "", "card_assessments.html" + query + "#focus=" + encodeURIComponent(row.id))},
        t("Usage & deck action →","Nutzung & Deckaktion →")) : h("a",{href:"index.html" + query},
        t("Open deck builder →","Zum Deckbau →"))),
      h("p",{class:"fit dim"},t("Deck fit depends on the selected deck and role. It does not change H.",
        "Deck-Fit hängt von Zieldeck und Funktion ab. Er ändert H nicht.")));
    detail.append(usage(row));
    return h("article",{class:"profile" + (fixed ? " pinned" : "")},h("div",{class:"card-grid"},art(row),detail));
  }
  function inspector() {
    const profiles = [];
    if (pinned) profiles.push(profile(pinned,true));
    if (chosen && chosen !== pinned) profiles.push(profile(chosen,false));
    if (pinned && pinned === chosen) profiles.push(h("p",{class:"empty"},t("Choose another card to compare.","Wähle jetzt eine zweite Karte aus der Liste.")));
    by("inspector").replaceChildren(...profiles);
  }
  function jump(step) {
    page += step;
    render();
    by("results").querySelector("button")?.focus();
  }
  async function load() {
    const request = ++loadId;
    data = chosen = pinned = null;
    by("workspace").hidden = true;
    by("metrics").replaceChildren();
    by("results").replaceChildren();
    by("inspector").replaceChildren();
    const url = new URL(location.href);
    if (url.searchParams.get("commander") === "" || url.searchParams.getAll("commander").length > 1 || [...url.searchParams.keys()].some(k => k !== "commander")) {
      by("plan").textContent = t("Unsupported context", "Kontext nicht unterstützt");
      by("loading").textContent = t("Select a commander above for 6 players / B3.", "Wähle oben den Commander für 6 Spieler / B3.");
      return;
    }
    if (!deck) {
      by("plan").textContent = t("Select Tam or Chulane","Wähle Tam oder Chulane");
      by("loading").textContent = t("No assessment for the current commander.","Keine Bewertungen für diesen Commander.");
      return;
    }
    by("plan").textContent = deck === "tam" ? "Tam · Superfriends" : t("Chulane · Ramp, landfall & draw","Chulane · Ramp, Landfall & Kartenvorteil");
    by("loading").textContent = t("Checking card judgments …","Kartenurteile werden geprüft …");
    try {
      const response = await fetch("/api/card-assessments/" + deck,{cache:"no-store"});
      if (!response.ok) throw Error("status");
      const loaded = A.project(await response.json(),deck);
      if (request !== loadId) return;
      data = loaded;
      coverage();
      const target = A.returnRow(data, url, deck);
      switchSource(target?.group || "catalog");
      by("loading").replaceChildren();
      by("workspace").hidden = false;
      if (target) {
        page = Math.floor(target.index / A.pageSize);
        if (page) render();
        const result = by("results").querySelectorAll(".result")[target.index % A.pageSize];
        result.click();
        result.focus();
      }
    } catch {
      if (request !== loadId) return;
      data = null;
      by("loading").replaceChildren(h("p",{},t("No verified judgments available. No older data substituted.",
        "Keine geprüften Bewertungen verfügbar. Ältere Daten werden nicht eingesetzt.")),button(t("Retry","Erneut versuchen"),load));
    }
  }
  switchLinks();
  by("lane").replaceChildren(...Object.entries(laneNames).map(([k,label])=>new Option(label,k)));
  by("find").addEventListener("input",()=>render(true));
  for (const el of ["lane","stage"]) by(el).addEventListener("change",()=>render(true));
  by("reset").onclick = () => {reset();by("find").focus();};
  by("next").onclick = () => jump(1);
  by("prev").onclick = () => jump(-1);
  by("results").addEventListener("keydown",e => {
    if (!["ArrowDown","ArrowUp","Home","End"].includes(e.key)) return;
    const items = [...by("results").querySelectorAll(".result")];
    const index = items.indexOf(e.target);
    if (index < 0) return;
    e.preventDefault();
    const target = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : index + (e.key === "ArrowDown" ? 1 : -1);
    const next = items[Math.max(0,Math.min(target,items.length-1))];
    next.focus();
    next.click();
  });
  window.addEventListener("pagehide",() => { ++loadId; by("workspace").hidden = true; });
  window.addEventListener("pageshow",e => { if (e.persisted) load(); });
  void load();
})();
