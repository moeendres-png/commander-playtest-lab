"use strict";
// Commander Studio: what all pages share. Colour scheme (system choice plus a toggle that is
// remembered), the area bar with the chosen commander, toasts, German error sentences, busy
// buttons and the data-state box. Text from data is always set as text, never as HTML.

const StudioUI = (() => {
  const THEME_KEY = "studio-theme";

  // ---------- remembered view settings (never anything that must persist) ----------
  function recall(key, fallback = null) {
    try { const value = localStorage.getItem(key); return value === null ? fallback : value; } catch (error) { return fallback; }
  }
  function remember(key, value) {
    try { localStorage.setItem(key, value); } catch (error) { /* private mode: no memory */ }
  }

  // ---------- colour scheme ----------
  const systemDark = () => window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  function effectiveTheme() {
    const chosen = document.documentElement.dataset.theme;
    return chosen === "light" || chosen === "dark" ? chosen : (systemDark() ? "dark" : "light");
  }
  function applyTheme(value) {
    if (value === "light" || value === "dark") document.documentElement.dataset.theme = value;
    else delete document.documentElement.dataset.theme;
  }
  // a page may name the scheme it starts with (the game table is dark) until the person chooses one
  applyTheme(recall(THEME_KEY, "") || document.documentElement.dataset.startTheme || "");

  // ---------- small helpers ----------
  // A name/chip that opens something on click must be reachable and operable by keyboard too.
  const NATIVE_CONTROLS = new Set(["BUTTON", "A", "INPUT", "SELECT", "TEXTAREA", "SUMMARY"]);
  function makeKeyboardOperable(node, props) {
    if (!props || !props.onclick || NATIVE_CONTROLS.has(node.tagName) || node.hasAttribute("tabindex")) return;
    if (!/(^|\s)(name|nm|chip)(\s|$)/.test(node.className)) return;
    node.setAttribute("tabindex", "0");
    if (node.tagName !== "TD") node.setAttribute("role", "button");
    node.addEventListener("keydown", (event) => {
      if (event.target === node && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); node.click(); }
    });
  }
  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (key === "class") node.className = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else if (key in node && key !== "list") node[key] = value;
      else node.setAttribute(key, value);
    }
    for (const child of children.flat(Infinity)) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child.nodeType ? child : document.createTextNode(String(child)));
    }
    makeKeyboardOperable(node, props);
    return node;
  }

  // replaceChildren shows a null argument as the text "null": drop empty children. The one
  // shared helper of every page; a page never keeps its own copy (#1404, WP-1).
  const kids = (...items) => items.filter((item) => item !== null && item !== undefined && item !== false);

  // ---------- page language: one string table per language ----------
  // Each page declares its language. The language is read when copy is needed, never cached. The matchers on server texts (regular
  // expressions in classifyError and mapFailureReason) are shared by both languages: the server
  // writes some of its texts in German (games.py), and the English card must still recognise them.
  const GERMAN_TEXTS = {
    errorPill: "Fehler",
    techDetails: "Technische Details",
    noDiagnostics: "Keine weiteren Diagnosen gemeldet.",
    seat: (number) => `Sitz ${number}`,
    action: { retrySeries: "Serie erneut starten", newGame: "Neue Partie starten", build: "Zum Deckbau", gamesList: "Zur Spieleliste", retry: "Erneut versuchen", checkDeck: "Deck im Deckbau prüfen", deleteGame: "Diese Partie löschen" },
    unclean: {
      title: "Ergebnis nicht gewertet",
      sentence: (extra) => `Die Partie lief bis zum Ende, aber der Engine-Prozess endete danach nicht sauber.${extra}`,
      seats: (list) => ` (nicht gewertete Sieger-Plätze: ${list})`,
      consequence: "Das Ergebnis wird zur Sicherheit nicht gewertet.",
    },
    decisionTimeout: {
      title: "Entscheidungs-Zeitlimit überschritten",
      sentence: "Die Regeln-Engine hat auf eine Entscheidung gewartet und das Zeitlimit erreicht.",
      batch: "Betroffene Partien wurden beendet.",
      game: "Die laufende Partie wurde beendet.",
    },
    bridgeTimeout: {
      title: "Engine hat nicht rechtzeitig geantwortet",
      sentence: "Die XMage-Bridge hat das Zeitlimit einer Anfrage überschritten.",
      batch: "Betroffene Partien wurden abgebrochen und zählen nicht in die Siegrate.",
      game: "Diese Partie konnte nicht fortgesetzt werden.",
    },
    bridgeError: {
      title: "Engine-Verbindung unterbrochen",
      sentence: "Die Regeln-Engine (XMage) wurde unerwartet beendet oder hat einen internen Fehler gemeldet.",
      batch: "Die betroffenen Partien wurden nicht zu Ende gespielt.",
      game: "Die Partie wurde beendet und nicht gewertet.",
    },
    bridgeStartFailed: {
      title: "Engine konnte nicht gestartet werden",
      sentence: "Die Regeln-Engine (XMage) konnte nicht gestartet werden — der Bridge-Prozess kam nicht hoch (häufige Ursachen: fehlende Engine-Dateien, oder das Engine-Programm kann auf diesem Computer nicht gestartet werden).",
      batch: "Die betroffenen Partien wurden nicht gespielt.",
      game: "Es wurde keine Partie gestartet und keine Spielzüge aufgezeichnet.",
    },
    validation: {
      title: "Deck oder Startvorgabe ungültig",
      sentence: "Das ausgewählte Deck erfüllt noch nicht alle Commander-Regeln (genau 100 Karten, 1–2 Commander).",
      consequence: "Es wurde keine Engine gestartet.",
    },
    startFailed: {
      title: "Start fehlgeschlagen",
      sentence: "Die Engine konnte diese Partie nicht starten (häufige Ursache: Deckgröße ungleich 100 Karten oder fehlende Engine-Dateien).",
      consequence: "Es wurden keine Spielzüge aufgezeichnet.",
    },
    network: {
      title: "Verbindung zum Studio unterbrochen",
      sentence: "Der lokale Studio-Server antwortet aktuell nicht.",
      batch: "Die Aktualisierung wurde angehalten; auf Wunsch erneut abfragen.",
      game: "Die Seite versucht es automatisch weiter — ob eine laufende Partie weiterläuft, ist derzeit unbekannt.",
    },
    cancelled: {
      title: "Vorgang abgebrochen",
      sentence: "Die Ausführung wurde abgebrochen.",
      batch: "Unfertige Partien zählen nicht in die Auswertung.",
      game: "Die Partie wurde vorzeitig beendet.",
    },
    fallback: {
      title: "Aktion nicht abgeschlossen",
      sentence: "Während der Ausführung ist ein unerwarteter Fehler aufgetreten.",
      batch: "Die Serie konnte nicht vollständig ausgewertet werden.",
      game: "Die Partie wurde nicht zu Ende gespielt.",
      serverSentence: (text) => germanError(text),
    },
    reason: {
      unknown: "unbekannter Grund", decisionTimeout: "Entscheidungs-Zeitlimit", engineTimeout: "Engine-Zeitlimit", engineError: "Engine-Fehler",
      startFailed: "Start fehlgeschlagen", deckValidation: "Deck-Validierung", cancelled: "abgebrochen", error: "Fehler",
    },
    busyTitle: "Wird geladen …",
    busyTimer: (seconds) => `Läuft seit ${num(seconds, 0)} s`,
    theme: { light: "☀ Hell", dark: "☾ Dunkel", toLight: "Zum hellen Farbschema wechseln", toDark: "Zum dunklen Farbschema wechseln" },
    bridge: {
      unknown: "Bridge-Stand unbekannt",
      sealed: (epoch) => (epoch ? `Bridge: versiegelt (${epoch})` : "Bridge: versiegelt"),
      sealedShort: "Bridge: versiegelt",
      ahead: "Bridge: Engine-Stand noch nicht qualifiziert",
      aheadShort: "Bridge: nicht qualifiziert",
      aheadExplain: "Diese Bridge liegt vor der versiegelten Qualifikations-Epoche: Partien und Serien laufen regulär als SIMULATED_RESULT, sind aber nicht durch die versiegelte Epoche abgedeckt.",
      rawCode: (state) => `Rohcode: ${state}`,
      sealedEpoch: (epoch) => `Versiegelte Epoche: ${epoch}`,
    },
  };
  // ---- English texts (lang="en") ----
  const ENGLISH_TEXTS = {
    errorPill: "Error",
    techDetails: "Technical details",
    noDiagnostics: "No further diagnostics were reported.",
    seat: (number) => `Seat ${number}`,
    action: { retrySeries: "Restart the series", newGame: "Start a new game", build: "Go to the deck builder", gamesList: "Back to the game list", retry: "Try again", checkDeck: "Check the deck in the builder", deleteGame: "Delete this game" },
    unclean: {
      title: "Result not counted",
      sentence: (extra) => `The game ran to the end, but the engine process did not exit cleanly afterwards.${extra}`,
      seats: (list) => ` (engine winners, not counted: ${list})`,
      consequence: "For safety the result is not counted.",
    },
    decisionTimeout: {
      title: "Decision time limit reached",
      sentence: "The rules engine waited for a decision and reached the time limit.",
      batch: "Affected games were ended.",
      game: "The running game was ended.",
    },
    bridgeTimeout: {
      title: "The engine did not answer in time",
      sentence: "The XMage bridge exceeded the time limit of a request.",
      batch: "Affected games were cancelled and do not count in the win rate.",
      game: "This game could not be continued.",
    },
    bridgeError: {
      title: "Engine connection lost",
      sentence: "The rules engine (XMage) ended unexpectedly or reported an internal error.",
      batch: "The affected games were not played to the end.",
      game: "The game was ended and not counted.",
    },
    bridgeStartFailed: {
      title: "Engine could not be started",
      sentence: "The rules engine (XMage) could not be started — the bridge process never came up (common causes: missing engine files, or the engine program cannot be launched on this machine).",
      batch: "The affected games were not played.",
      game: "No game was started and no moves were recorded.",
    },
    validation: {
      title: "Deck or start setting invalid",
      sentence: "The selected deck does not meet the Commander rules yet (exactly 100 cards, 1-2 commanders).",
      consequence: "No engine was started.",
    },
    startFailed: {
      title: "Start failed",
      sentence: "The engine could not start this game (common cause: a deck size other than 100 cards or missing engine files).",
      consequence: "No moves were recorded.",
    },
    network: {
      title: "Connection to the Studio lost",
      sentence: "The local Studio server is not answering right now.",
      batch: "The update was paused; query again on request.",
      game: "The page keeps trying automatically; whether a running game continues is currently unknown.",
    },
    cancelled: {
      title: "Run cancelled",
      sentence: "The run was cancelled.",
      batch: "Unfinished games do not count in the evaluation.",
      game: "The game was ended early.",
    },
    fallback: {
      title: "Action did not finish",
      sentence: "An unexpected error occurred during the run.",
      batch: "The series could not be evaluated completely.",
      game: "The game was not played to the end.",
      serverSentence: (text) => englishError(text),
    },
    reason: {
      unknown: "unknown reason", decisionTimeout: "decision time limit", engineTimeout: "engine time limit", engineError: "engine error",
      startFailed: "start failed", deckValidation: "deck validation", cancelled: "cancelled", error: "Error",
    },
    busyTitle: "Loading …",
    busyTimer: (seconds) => `Running for ${seconds} s`,
    theme: { light: "☀ Light", dark: "☾ Dark", toLight: "Switch to the light color scheme", toDark: "Switch to the dark color scheme" },
    bridge: {
      unknown: "Bridge status unknown",
      sealed: (epoch) => (epoch ? `Bridge: sealed (${epoch})` : "Bridge: sealed"),
      sealedShort: "Bridge: sealed",
      ahead: "Bridge: engine state not qualified yet",
      aheadShort: "Bridge: not qualified",
      aheadExplain: "This bridge is ahead of the sealed qualification epoch: games and series run as SIMULATED_RESULT but are not covered by the sealed epoch.",
      rawCode: (state) => `Raw code: ${state}`,
      sealedEpoch: (epoch) => `Sealed epoch: ${epoch}`,
    },
  };
  // ---- end English texts ----
  const pageIsEnglish = () => typeof document !== "undefined" && Boolean(document.documentElement) && document.documentElement.lang === "en";
  // SIMULATE follows the page language like every other view, so a workspace render
  // beside it needs no language of its own any more.
  const withWorkspacePresentation = (render) => render();
  const texts = () => (pageIsEnglish() ? ENGLISH_TEXTS : GERMAN_TEXTS);

  const workspacePageEnglish = () => pageIsEnglish() && typeof location !== "undefined" &&
    /^(?:|tisch\.html|index\.html|tierliste\.html|bewertungen\.html|decks\.html|daten\.html|spielen\.html|simulieren\.html)$/.test(String(location.pathname || "").split("/").pop());
  const workspaceEnglish = () => workspacePageEnglish();
  const workspaceText = (english, german) => workspaceEnglish() ? english : german;
  const unknownValue = () => workspaceText("unknown", "unbekannt");


  // ---------- toasts ----------
  let toastTimer = 0;
  function toast(text, kind = "") {
    let box = document.getElementById("toast");
    if (!box) { box = el("div", { id: "toast", role: "status", "aria-live": "polite" }); document.body.append(box); }
    box.textContent = text;
    box.className = kind;
    box.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { box.hidden = true; }, kind === "error" ? 7000 : 4000);
  }
  const fail = (text) => toast(text, "error");

  // ---------- German sentences for server errors ----------
  const FIELD_NAMES = {
    min_main_cards: "Mindestgröße Hauptdeck", min_universe: "Mindest-Universum", date_from: "Datum ab", date_to: "Datum bis",
    min_coverage: "Mindest-Datenlage", min_components: "Mindestanzahl Signale", must_contain: "Muss enthalten",
    platforms: "Plattformen", cohorts: "Kohorten", commanders: "Commander", weights: "Gewichte", tier_cuts: "Tier-Grenzen",
    min_denominators: "Mindest-Nenner", name: "Name", commander: "Commander", settings: "Einstellungen",
  };
  function fieldName(loc) {
    const parts = (loc || []).filter((part) => part !== "body" && part !== "query" && part !== "path");
    return parts.map((part) => FIELD_NAMES[part] || String(part)).join(" / ") || "Eingabe";
  }
  function pydanticSentence(item) {
    const field = fieldName(item.loc), ctx = item.ctx || {};
    switch (item.type) {
      case "greater_than_equal": return `${field}: Der Wert muss mindestens ${ctx.ge} sein.`;
      case "less_than_equal": return `${field}: Der Wert darf höchstens ${ctx.le} sein.`;
      case "greater_than": return `${field}: Der Wert muss größer als ${ctx.gt} sein.`;
      case "less_than": return `${field}: Der Wert muss kleiner als ${ctx.lt} sein.`;
      case "missing": return `${field}: Dieses Feld fehlt.`;
      case "string_too_short": return `${field}: Der Text ist zu kurz.`;
      case "string_too_long": return `${field}: Der Text ist zu lang (höchstens ${ctx.max_length} Zeichen).`;
      case "too_long": return `${field}: Zu viele Einträge (höchstens ${ctx.max_length}).`;
      case "extra_forbidden": return `${field}: Dieses Feld gibt es nicht.`;
      case "int_parsing": case "int_type": case "float_parsing": case "float_type": return `${field}: Hier ist eine Zahl nötig.`;
      case "bool_parsing": case "bool_type": return `${field}: Hier ist ja oder nein nötig.`;
      default: return `${field}: Der Wert ist nicht erlaubt.`;
    }
  }
  const KNOWN = [
    [/^unknown commander, preset, profile or universe profile/, "Commander, Voreinstellung, Einstellung oder Universum ist unbekannt."],
    [/^unknown universe profile/, "Dieses Universum gibt es nicht."],
    [/^unknown strength profile/, "Diese gespeicherte Einstellung gibt es nicht."],
    [/^commander not in the collection/, "Der Commander steht nicht in der Sammlung."],
    [/^unknown card/, "Diese Karte kennt das Studio nicht."],
    [/^unknown revision/, "Diesen Stand gibt es nicht."],
    [/^unknown deck/, "Dieses Deck gibt es nicht."],
    [/^local use only/, "Das Studio läuft nur auf diesem Rechner."],
    [/^missing request marker/, "Die Anfrage kam nicht von der Studio-Seite."],
    [/^the universe is defined for/, "Dieses Universum gehört zu einem anderen Commander."],
    [/^unknown universe card/, "Diese Karte kennt das Studio nicht. Wähle eine Karte aus der Vorschlagsliste."],
    [/^(Not Found|Unprocessable)/i, "Die Eingabe ist nicht gültig."],
    [/^Failed to fetch|NetworkError|Load failed/i, "Das Studio ist nicht erreichbar. Läuft der Server noch?"],
  ];
  function germanError(error) {
    const detail = error && error.detail !== undefined ? error.detail : error && error.message !== undefined ? error.message : String(error);
    if (Array.isArray(detail)) return detail.map(pydanticSentence).join(" ");
    const text = String(detail);
    if (/[äöüß]|Wähle|Teilmenge|Diese Karte|Gib ein|im Deck|Sammlung|nicht erlaubt|Piloten-Kartenwissen/.test(text)) return text; // the server already wrote German
    for (const [pattern, sentence] of KNOWN) if (pattern.test(text)) return sentence;
    return `Das hat nicht geklappt (${text}).`;
  }
  // ---------- English sentences for server errors (the PLAY page, #1167) ----------
  // The same two steps as germanError (a validation list becomes sentences, a known server text
  // becomes a friendly sentence), worded in English for the English PLAY page. The German pages keep
  // germanError; nothing here changes what they show.
  const FIELD_NAMES_EN = {
    min_main_cards: "Minimum main deck size", min_universe: "Minimum universe", date_from: "Date from", date_to: "Date to",
    min_coverage: "Minimum data coverage", min_components: "Minimum number of signals", must_contain: "Must contain",
    platforms: "Platforms", cohorts: "Cohorts", commanders: "Commanders", weights: "Weights", tier_cuts: "Tier cuts",
    min_denominators: "Minimum denominators", name: "Name", commander: "Commander", settings: "Settings",
  };
  function fieldNameEnglish(loc) {
    const parts = (loc || []).filter((part) => part !== "body" && part !== "query" && part !== "path");
    return parts.map((part) => FIELD_NAMES_EN[part] || String(part)).join(" / ") || "Input";
  }
  function pydanticSentenceEnglish(item) {
    const field = fieldNameEnglish(item.loc), ctx = item.ctx || {};
    switch (item.type) {
      case "greater_than_equal": return `${field}: The value must be at least ${ctx.ge}.`;
      case "less_than_equal": return `${field}: The value must be at most ${ctx.le}.`;
      case "greater_than": return `${field}: The value must be greater than ${ctx.gt}.`;
      case "less_than": return `${field}: The value must be less than ${ctx.lt}.`;
      case "missing": return `${field}: This field is missing.`;
      case "string_too_short": return `${field}: The text is too short.`;
      case "string_too_long": return `${field}: The text is too long (at most ${ctx.max_length} characters).`;
      case "too_long": return `${field}: Too many entries (at most ${ctx.max_length}).`;
      case "extra_forbidden": return `${field}: This field does not exist.`;
      case "int_parsing": case "int_type": case "float_parsing": case "float_type": return `${field}: A number is needed here.`;
      case "bool_parsing": case "bool_type": return `${field}: Yes or no is needed here.`;
      default: return `${field}: The value is not allowed.`;
    }
  }
  const KNOWN_EN = [
    [/^unknown commander, preset, profile or universe profile/, "The commander, preset, profile or universe is unknown."],
    [/^unknown universe profile/, "This universe does not exist."],
    [/^unknown strength profile/, "This saved setting does not exist."],
    [/^commander not in the collection/, "The commander is not in the collection."],
    [/^unknown card/, "The Studio does not know this card."],
    [/^unknown revision/, "This revision does not exist."],
    [/^unknown deck/, "This deck does not exist."],
    [/^local use only/, "The Studio only runs on this computer."],
    [/^missing request marker/, "The request did not come from the Studio page."],
    [/^the universe is defined for/, "This universe belongs to another commander."],
    [/^unknown universe card/, "The Studio does not know this card. Choose a card from the suggestion list."],
    [/^(Not Found|Unprocessable)/i, "The input is not valid."],
    [/^Failed to fetch|NetworkError|Load failed/i, "The Studio is not reachable. Is the server still running?"],
  ];
  const WORKSPACE_ERRORS_EN = [
    [/^Diese Karte kennt das Studio nicht: (.+)\. Wähle eine Karte aus der Vorschlagsliste\.$/, "The Studio does not know these card names: $1. Choose a card from the suggestions."],
    [/^Zweig hat sich geändert; Entwurf ist veraltet\. Lade den aktuellen Stand, um nichts zu überschreiben\.$/, "The variant changed and the draft is out of date. Load the latest revision to avoid overwriting it."],
    [/^Zweig hat sich geändert; Entwurf ist veraltet: der Zweig existiert bereits\. Wähle einen anderen Namen oder lade den aktuellen Stand\.$/, "This variant already exists. Choose another name or load the latest revision."],
    [/^In einem anderen Tab wurde ein neuer Stand gespeichert\. Lade den aktuellen Stand, um nichts zu überschreiben\.$/, "A new revision was saved in another tab. Load the latest revision to avoid overwriting it."],
    [/^(.+) ist nicht in deiner Sammlung\.$/, "$1 is not in your collection."],
    [/^(.+) ist im Commander-Format nicht erlaubt\.$/, "$1 is not legal in Commander."],
    [/^Für (.+) ist keine freie Kopie in der Sammlung\.$/, "There is no available copy of $1 in your collection."],
    [/^Diese Karte gehört nicht zum Kartenpool von (.+?): (.+)\. Wähle eine Karte aus der Vorschlagsliste\.$/, "Outside the card pool for $1: $2. Choose a card from the suggestions."],
    [/^(.+) ist der Commander und steckt in jedem Deck\. Wähle eine andere Karte als Filter\.$/, "$1 is the commander and is in every deck. Choose a different card as a filter."],
    [/^Speicher belegt, bitte erneut versuchen\.$/, "The Studio store is busy. Try again."],
    [/^Der Entwurf wurde in einem anderen Tab oder auf einer anderen Seite geändert\. Lade den aktuellen Stand, um nichts zu überschreiben\.$/, "The draft changed in another tab or page. Load the latest draft to avoid overwriting it."],
    [/^Der Entwurf wurde in einem anderen Tab oder auf einer anderen Seite geändert und wird nicht verworfen\. Lade den aktuellen Stand\.$/, "The draft changed in another tab or page and was not discarded. Load the latest draft."],
    [/^Der Entwurf wurde in einem anderen Tab gespeichert oder verworfen\./, "The draft was saved or discarded in another tab. Load the latest revision."],
    [/^Entwurf wurde in einem anderen Tab geändert; nichts gespeichert\. Lade den aktuellen Stand, um nichts zu überschreiben\.$/, "The draft changed in another tab; nothing was saved. Load the latest revision to avoid overwriting it."],
    [/^Das Deck wurde gleichzeitig angelegt; bitte erneut anlegen\.$/, "The deck was created in another request. Try creating it again."],
    [/^Das Deck wurde gleichzeitig angelegt; bitte erneut kopieren\.$/, "The deck was created in another request. Try copying it again."],
    [/^(.+) ist der Commander dieses Decks und zählt schon mit\.$/, "$1 is the commander and already counts toward this deck."],
    [/^(.+) passt nicht in die Farbidentität des Commanders dieses Decks\.$/, "$1 does not fit the commander’s color identity."],
    [/^Alle freien Kopien von (.+) sind schon im Deck\.$/, "All available copies of $1 are already in the deck."],
    [/^(.+) ist schon im Deck \(nur eine Kopie erlaubt\)\.$/, "$1 is already in the deck; only one copy is allowed."],
    [/^(.+) ist nicht im Deck, es gibt nichts zu entfernen\.$/, "$1 is not in the deck. There is nothing to remove."],
    [/^die neue Karte steht schon im Deck$/, "The card to add is already in the deck."],
    [/^die zu kürzende Karte steht nicht im Deck$/, "The card to cut is not in the deck."],
  ];
  // Sentences the server writes into the JSON of the simulation views. The responses stay as they
  // are; the English views word them here. A part of a sentence (a table, a check, a prefix) goes
  // through the same table again. Ids, names and numbers inside a sentence are kept.
  const part = (text) => serverSentenceEnglish(text);
  const parts = (text) => String(text).split(", ").map(part).join(", ");
  const literal = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const exactly = (german, english) => [new RegExp(`^${literal(german)}$`), english];
  // {} stands for an id, a number or a name; it is kept as it is, in the same order
  const template = (german, english) => [new RegExp(`^${german.split("{}").map(literal).join("(.+?)")}$`),
    (_, ...found) => english.split("{}").map((piece, i) => (i ? found[i - 1] : "") + piece).join("")];
  const resume = (german, english, source = `${german} (nicht fortsetzbar)`) => template(source, `${english} (cannot be resumed)`);
  const SERVER_SENTENCES_EN = [
    // wrappers first, so that the inner sentence is worded on its own
    [/^Holm-Familienmitglied (\S+): (.+)$/, (_, id, rest) => `Holm family member ${id}: ${part(rest)}`],
    [/^(.+) \(Einzeltest, vor Holm\)$/, (_, rest) => `${part(rest)} (single test, before Holm)`],
    [/^nicht auswertbar \((.+)\)$/, (_, rest) => `not evaluable (${part(rest)})`],
    [/^kein Ergebnis gezeigt \((.+)\)$/, (_, rest) => `no result shown (${part(rest)})`],
    // short words the server uses as a value
    exactly("unbekannt", "unknown"), exactly("gemessen", "measured"), exactly("offen", "open"), exactly("übernommen", "adopted"),
    exactly("übernommen (ungetestet)", "adopted (untested)"), exactly("verworfen", "rejected"), exactly("aktiv", "active"),
    exactly("zurückgezogen", "withdrawn"), exactly("abgeschlossen", "completed"), exactly("abgebrochen", "cancelled"),
    exactly("fehlgeschlagen", "failed"), exactly("nicht abgeschlossen", "not completed"),
    exactly("vorzeitig gestoppt nach Regel", "stopped early by rule"),
    exactly("Plan-SHA passt nicht zum Ergebnis (zählt nicht)", "Plan SHA does not match the result (does not count)"),
    exactly("aus Plan und gespielten Partien", "from plan and played games"), exactly("aus den gespielten Partien", "from the played games"),
    // run modes
    exactly("ENTSCHEIDEN", "DECIDE"), exactly("SCHÄTZEN", "ESTIMATE"), exactly("ERKUNDUNG", "EXPLORATION"),
    exactly("Sequentiell (Schwelle + Looks, Selbst-Stopp)", "Sequential (threshold + looks, stops itself)"),
    exactly("Festes n (Schätzwert ± CI, kein Signifikanz-Label)", "Fixed n (estimate ± CI, no significance label)"),
    exactly("Kleines Budget (dauerhaft als ERKUNDUNG markiert)", "Small budget (permanently marked as EXPLORATION)"),
    // planning
    [/^Tische mit (\d+) Sitzen sind nicht freigegeben: Das Studio startet (\d+) bis (\d+) Sitze\. Die Planung zeigt, was eine Serie wäre; gestartet wird sie erst nach Qualifikation und Owner-Freigabe \(E15 Q5\)\.$/, "Tables with $1 seats are not released: the Studio starts $2 to $3 seats. The planning shows what a series would be; it is only started after qualification and Owner release (E15 Q5)."],
    [/^Chulane (\d+)-Karten-Tausch \(gleicher Plan\)$/, "Chulane $1-card swap (same plan)"],
    [/^Precon (\d+)-Karten-Tausch \((\d+) Precons, Sitz (\d+)\)$/, "Precon $1-card swap ($2 precons, seat $3)"],
    [/^#(\d+) (.*?)\(Kommentar (\d+)\)$/, "#$1 $2(comment $3)"],
    exactly("#1590 Issue-Text", "#1590 issue text"),
    exactly("Ausreißer", "Outlier"),
    [/^Zensurrate ([\d.]+) % > Grenze ([\d.]+) %$/, "Censoring rate $1% > limit $2%"],
    // readiness audit
    exactly("XMage-/Piloten-Kartendaten sind nicht lesbar.", "XMage / pilot card data is not readable."),
    exactly("XMage-/Piloten-Kartendaten konnten nicht vollständig gelesen werden.", "XMage / pilot card data could not be read completely."),
    // playgroup reference and validity block
    [/^Direkter Vergleich mit Playgroup-Referenz \(4 Sitze, n = ([\d.]+), Stand ([\d-]+); Casual, Selbstangabe, Sitz nicht randomisiert, Unentschieden ausgeschlossen\)\.$/, (_, n, asOf) =>
      `Direct comparison with the playgroup reference (4 seats, n = ${n.replace(/\./g, ",")}, as of ${asOf}; casual, self-reported, seat not randomized, draws excluded).`],
    [/^Playgroup-Referenz gilt nur für 4 Sitze \(diese Serie: (\d+) Sitze\); kein direkter Vergleich\.$/, "The playgroup reference applies to 4 seats only (this series: $1 seats); no direct comparison."],
    exactly("Playgroup-Referenz gilt nur für 4 Sitze (Tischgröße unbekannt); kein direkter Vergleich.", "The playgroup reference applies to 4 seats only (table size unknown); no direct comparison."),
    [/^Gilt für diese Piloten \(Fingerabdruck: (.*)\), diese Pods \((.*)\), diese Engine-Version \((.*)\); keine Aussage über menschliches Spiel\.$/, (_, pilots, pods, version) => `Holds for these pilots (fingerprint: ${part(pilots)}), these pods (${part(pods)}), this engine version (${part(version)}); says nothing about human play.`],
    // consistency table
    exactly("Exakt gerechnet", "Computed exactly"), exactly("Engine, pilotunabhängig", "Engine, pilot-independent"), exactly("Engine, pilotabhängig", "Engine, pilot-dependent"),
    exactly("Hypergeometrie / Manakurve", "Hypergeometry / mana curve"),
    exactly("Abgeschlossene Partien (vs. Abbrüche/Fehler)", "Completed games (vs. cancellations/errors)"),
    exactly("Siegrate (95 %-Wilson-CI)", "Win rate (95% Wilson CI)"),
    exactly("Partiedauer bis Abschluss (zensiert)", "Game length to completion (censored)"),
    exactly("separat aus Deckliste exakt berechnet", "computed exactly and separately from the decklist"),
    [/^(\d+\/\d+) abgeschlossen, (\d+) fehlgeschlagen, (\d+) abgebrochen, (\d+) unentschieden$/, "$1 completed, $2 failed, $3 cancelled, $4 draws"],
    [/^(?:Median Runde (\S+)|nicht erreicht) \((\d+\/\d+) erreicht, (\d+) nicht erreicht(?:; (\d+) von (\d+) geplanten nie gestartet \(fehlend, nicht zensiert\))?\)$/,
      (_, median, reached, missed, never, planned) => `${median === undefined ? "not reached" : `Median round ${median}`} (${reached} reached, ${missed} not reached${never === undefined ? "" : `; ${never} of ${planned} planned never started (missing, not censored)`})`],
    exactly("nicht erreicht", "not reached"),
    // decision aid
    exactly("Modell: Normalverteilung mit dem Seed-Cluster-Standardfehler der Serie; Annahme vor der Serie: wahre Differenz um 0 mit Streuung 5 pp. Gilt für diese Piloten, diesen Tisch und diese Engine-Version.",
      "Model: normal distribution with the seed cluster standard error of the series; assumption before the series: true difference around 0 with a spread of 5 pp. Holds for these pilots, this table and this engine version."),
    exactly("Beides ist vertretbar: Der mittlere Verlust liegt jeweils bei höchstens 0,5 pp.", "Either is defensible: the average loss is at most 0.5 pp in both cases."),
    exactly("Übernehmen ist vertretbar: Der mittlere Verlust liegt bei höchstens 0,5 pp.", "Adopting is defensible: the average loss is at most 0.5 pp."),
    exactly("Behalten ist vertretbar: Der mittlere Verlust liegt bei höchstens 0,5 pp.", "Keeping is defensible: the average loss is at most 0.5 pp."),
    exactly("Die Daten reichen noch nicht: Der mittlere Verlust liegt bei beiden über 0,5 pp.", "The data is not enough yet: the average loss is above 0.5 pp for both."),
    exactly("kein Ergebnis", "no result"),
    exactly("Kontrollserie: sie prüft das Verfahren, keine Deckentscheidung", "Control series: it tests the method, not a deck decision"),
    exactly("Zensierung: zu viele oder einseitig fehlende Paare", "Censoring: too many pairs missing, or missing on one side"),
    exactly("keine auswertbaren Paare", "no evaluable pairs"),
    [/^nur (\d+) Seeds, nötig sind (\d+)$/, "only $1 seeds, $2 are needed"],
    exactly("keine Streuung zwischen den Seeds: Unsicherheit unbekannt", "no spread between the seeds: uncertainty unknown"),
    // evidence maturity (R0 to R3) and verdicts
    exactly("R0 Erkundung", "R0 exploration"), exactly("R1 bestätigt (frische Seeds, Holm)", "R1 confirmed (fresh seeds, Holm)"),
    exactly("R2 bestätigt mit Kontrollen", "R2 confirmed with controls"),
    exactly("R3 bestätigt mit Pilot-Audit und gedeckter Bridge", "R3 confirmed with pilot audit and a covered bridge"),
    exactly("kein Reifegrad (Beleg fehlt)", "no evidence maturity (evidence missing)"),
    exactly("R0 (Kontrolle, keine Bestätigung)", "R0 (control, not a confirmation)"),
    exactly("TAM: kein Simulations-Abzeichen vor der Zählung der Sim-Bereitschaft je Kohorte (E15 Q3)", "TAM: no simulation badge before simulation readiness is counted per cohort (E15 Q3)"),
    exactly("Positiv-/Negativkontrolle, Karten-Kompetenzprüfung, Pilot-Audit und Owner-Annahme „vor Qualifikation“ sind im Studio noch nicht erfasst: R2 und R3 sind nicht erreichbar.",
      "Positive/negative control, card competence check, pilot audit and Owner acceptance “before qualification” are not recorded in the Studio yet: R2 and R3 cannot be reached."),
    exactly("keine Auswertungsbasis", "no basis for evaluation"),
    exactly("Ergebnis widerspricht der gespeicherten Differenz", "the result contradicts the saved difference"),
    exactly("nachweisbare Differenz unbekannt", "detectable difference unknown"),
    exactly("Mittelwert und Vorzeichentest zeigen in verschiedene Richtungen", "mean and sign test point in different directions"),
    exactly("belegt besser (B gegenüber A)", "evidence favors B over A"), exactly("belegt schlechter (B gegenüber A)", "evidence favors A over B"),
    [/^kein nachweisbarer Unterschied ab ([\d.]+) pp \(y = nachweisbar mit 80 % Power\)$/, "no detectable difference of $1 pp or more (y = detectable with 80% power)"],
    exactly("kein nachweisbarer Unterschied nach Holm (Empfindlichkeit nach Korrektur unbekannt)", "no difference detectable after Holm (sensitivity after correction unknown)"),
    exactly("kein nachweisbarer Unterschied auf Familienniveau (Empfindlichkeit auf diesem Niveau unbekannt)", "no difference detectable at family level (sensitivity at this level unknown)"),
    exactly("nicht entschieden, vorzeitig beendet (eine Entscheidung im geplanten Umfang war unwahrscheinlich geworden)", "not decided, ended early (a decision within the planned size had become unlikely)"),
    [/^Hinweis (besser|schlechter) \(Erkundung, unbestätigt; B gegenüber A\)$/, (_, word) => `Hint: ${word === "besser" ? "better" : "worse"} (exploration, unconfirmed; B vs A)`],
    exactly("Befund zum aktuellen Stand", "Finding on the current revision"),
    exactly("Befund zum direkten Vorgänger", "Finding on the direct predecessor"),
    exactly("Befund zu einem anderen Stand (nicht der aktuelle)", "Finding on another revision (not the current one)"),
    exactly("Reifegrad unter R2", "evidence maturity below R2"),
    exactly("Befund gehört nicht zum aktuellen Stand oder direkten Vorgänger", "the finding is not about the current revision or its direct predecessor"),
    exactly("Pilot-Fingerabdruck nicht aktuell oder unbekannt", "pilot fingerprint not current or unknown"),
    exactly("Bridge-JAR nicht aktuell oder unbekannt", "bridge JAR not current or unknown"),
    exactly("Basis-Wiederverwendung ohne bestandene Stichproben-Gegenprobe", "base reuse without a passed spot check"),
    exactly("Abgeleitete Partien nicht lesbar", "Derived games not readable"),
    exactly("Abgeleitete Partien ohne bestandene Stichprobe", "Derived games without a passed spot check"),
    exactly("Tischgröße unbekannt: Plan und gespielte Partien weichen ab", "Table size unknown: plan and played games differ"),
    exactly("Tischgröße unbekannt: Sitzzahl der gespielten Partien nicht lesbar", "Table size unknown: seat count of the played games not readable"),
    exactly("Tischgröße geplant, nicht an Partien geprüft", "Table size planned, not checked against games"),
    exactly("Tischgröße unbekannt: weder Plan noch gespielte Partien nennen sie", "Table size unknown: neither the plan nor the played games name it"),
    exactly("Tischgröße nicht belegt", "Table size not confirmed"), exactly("Tischgröße unbekannt", "Table size unknown"),
    [/^Tisch mit (\d+) Sitzen \(Zufallsbasis 1\/(\d+)\)$/, "Table with $1 seats (chance baseline 1/$2)"],
    [/^Tisch mit (\d+) Sitzen \(geplant, nicht an Partien geprüft\)$/, "Table with $1 seats (planned, not checked against games)"],
    [/^Holm-Familie: (\d+) Bestätigung\(en\) mit derselben Basis und demselben Tisch; eine spätere Bestätigung derselben Familie kann dieses Ergebnis zurückhalten$/, "Holm family: $1 confirmation(s) with the same base and the same table; a later confirmation of the same family can hold this result back"],
    exactly("Ergebnis durch Holm zurückgehalten", "Result held back by Holm"),
    exactly("Ergebnis auf dem kleineren Familienniveau zurückgehalten (auf dem eigenen Niveau der Serie entschieden)", "Result held back at the smaller family level (decided at the series' own level)"),
    [/^Geteilter Basis-Arm \(#1589\): (\S+) \/ (\S+) Basis-Partien wiederverwendet \(Gegenprobe (\S+) \/ (\S+) identisch\); Holm-Bonferroni bleibt ohne Unabhängigkeitsannahme gültig, Vergleiche derselben Familie sind positiv korreliert$/, "Shared base arm (#1589): $1 / $2 base games reused (counter-check $3 / $4 identical); Holm-Bonferroni stays valid without an independence assumption, comparisons of one family are positively correlated"],
    [/^Kopie verworfen \(#2523\): Stichprobe (\d+) abweichend; alle Partien der Serie gespielt$/, "Copy discarded (#2523): $1 spot check(s) differed; all games of the series played"],
    [/^(\S+) \/ (\S+) Partien der Variante abgeleitet, nicht gespielt \(#2523\): die getauschten Karten kamen im Grunddeck-Spiel nicht vor; Stichprobe (\d+) nachgespielt, (\d+) abweichend$/, "$1 / $2 variant games derived, not played (#2523): the swapped cards did not come up in the base deck game; $3 spot check(s) replayed, $4 differed"],
    exactly("Alt-Serie ohne Plan: höchstens R0", "Legacy series without a plan: R0 at most"),
    exactly("Paare (abgeschlossen / geplant)", "pairs (completed / planned)"),
    // experiments
    exactly("Alt-Serie ohne Plan (vor #1658)", "Legacy series without a plan (before #1658)"),
    exactly("Studio-Store, Tabellen experiment/experiment_arm", "Studio store, tables experiment/experiment_arm"),
    exactly("Deck unbekannt: kein Reifegrad (unbekannt)", "Deck unknown: no evidence maturity (unknown)"),
    [/^Serie (\S+) ist im Deck-Verlauf mehrfach verknüpft: kein Reifegrad \(unbekannt\)$/, "Series $1 is linked more than once in the deck history: no evidence maturity (unknown)"],
    exactly("kein Befund im Deck-Verlauf (unbekannt)", "no finding in the deck history (unknown)"),
    exactly("Prüfung nicht verfügbar (fail-closed)", "Check not available (fail-closed)"),
    exactly("ungültige Serien-ID", "invalid series ID"),
    [/^Serie läuft oder startet gerade im Prozess \(status=(.*)\)$/, "Series is running or starting in the process (status=$1)"],
    exactly("Serie läuft noch (Lock aktiv)", "Series is still running (lock active)"),
    exactly("progress.jsonl ist nicht leer (Spiele bereits begonnen)", "progress.jsonl is not empty (games already started)"),
    exactly("journal.jsonl ist nicht leer (Spiele bereits protokolliert)", "journal.jsonl is not empty (games already recorded)"),
    exactly(".paired.json ist unlesbar oder korrupt", ".paired.json is unreadable or corrupt"),
    [/^Serie läuft noch oder ist ausstehend \(status=(.*)\)$/, "Series is still running or pending (status=$1)"],
    exactly("Serie hat bereits mindestens einen Look (looks_used > 0)", "Series already has at least one look (looks_used > 0)"),
    exactly("Serie hat bereits ein Ergebnis", "Series already has a result"),
    exactly("es wurden bereits Paare versucht", "pairs have already been attempted"),
    exactly("es wurden bereits Spiele gespielt", "games have already been played"),
    exactly("Alt-Serie ohne Plan kann nicht zurückgezogen werden", "A legacy series without a plan cannot be withdrawn"),
    exactly("Plan wurde bereits zurückgezogen", "The plan has already been withdrawn"),
    [/^unbekannter Plan-Status \((.*)\)$/, "unknown plan status ($1)"],
    [/^Experiment ist bereits entschieden \((.*)\)$/, "The experiment is already decided ($1)"],
    [/^Plan-Datei ist nicht intakt \((.*)\)$/, "Plan file is not intact ($1)"],
    exactly("Bestätigung ohne table_hash: Holm-Familie nicht prüfbar (fail-closed)", "Confirmation without table_hash: Holm family cannot be checked (fail-closed)"),
    // number contract of a saved series
    exactly("Differenz (B - A) der Paar-Serie", "Difference (B - A) of the paired series"),
    exactly("gespeicherte Paar-Serie (gleiche Seeds, Sitze und Gegner-Tisch)", "saved paired series (same seeds, seats and opponent table)"),
    [/^Tisch (.+?) · (Tisch mit \d+ Sitz(?:en)?|Tischgröße unbekannt)$/, (_, pod, size) => `Table ${pod} · ${part(size)}`],
    [/^Tisch mit (\d+) Sitz(?:en)?$/, "Table with $1 seats"],
    [/^Stopp: (.*)$/, "Stop: $1"], [/^Ausrichtung: (.*)$/, "Alignment: $1"], [/^Bridge-Zustand: (.*)$/, (_, states) => `Bridge state: ${parts(states)}`],
    exactly("Konstante", "constant"),
    // notes on copied games (paired result)
    [/^Abgeleitete Partien verworfen: (\S+) konnte beim Nachspielen nicht geprüft werden \(Protokoll fehlt oder Partie unvollständig\); alle Partien der Serie sind gespielt \(#2523\)$/, "Derived games discarded: $1 could not be checked on replay (log missing or game incomplete); all games of the series are played (#2523)"],
    [/^Abgeleitete Partien verworfen: (\S+) lief beim Nachspielen anders als vorhergesagt; alle Partien der Serie sind gespielt \(#2523\)$/, "Derived games discarded: $1 went differently on replay than predicted; all games of the series are played (#2523)"],
    [/^(\d+) von (\d+) Partien der Variante sind abgeleitet, nicht gespielt: Die getauschten Karten kamen im Grunddeck-Spiel nicht vor\. (\d+) solche Partien wurden nachgespielt, alle gleich \(#2523\)$/, "$1 of $2 variant games are derived, not played: the swapped cards did not come up in the base deck game. $3 such games were replayed, all identical (#2523)"],
    // refusals at the start of a paired series
    [/^purpose muss eines von (.+) sein$/, "purpose must be one of $1"],
    exactly("Basis und Variante müssen zwei verschiedene Stände sein", "Base and variant must be two different revisions"),
    [/^budget_pairs muss zwischen (\d+) und (\d+) liegen$/, "budget_pairs must be between $1 and $2"],
    exactly("budget_pairs muss mindestens 1 sein", "budget_pairs must be at least 1"),
    exactly("look_every_pairs muss mindestens 1 sein", "look_every_pairs must be at least 1"),
    [/^ein Tisch mit (\d+) Sitzen braucht (\d+) Gegner, angegeben sind (\d+)$/, "a table with $1 seats needs $2 opponents, $3 are given"],
    [/^Tischgröße muss zwischen (\d+) und (\d+) liegen(.*)$/, "Table size must be between $1 and $2$3"],
      // refusals at the start of a series or batch
    [/^(a game requires \d+ to \d+ opponents) \(zwischen \d+ und \d+\)$/, "$1"],
    template("Unbekannter Gegnertisch (pod): {}", "unknown opponent table (pod): {}"),
    template("Der Gegnertisch {} nennt nur {} Decks, ein Tisch mit {} Sitzen braucht {}; es wird nichts aufgefüllt", "the opponent table {} names only {} decks, a table with {} seats needs {}; nothing is filled up"),
    template("Unbekanntes Gegner-Deck: {}", "unknown opponent deck: {}"),
    exactly("Gegner-Decks dürfen nicht doppelt vorkommen", "opponent decks must not appear twice"),
    exactly("leere Gegner-Kennung", "empty opponent ID"),
    template("Ungültiges Commander-Deck: {} von {} Karten und {} Commander (erforderlich: genau {} Karten und 1 bis 2 Commander). Bitte vor dem Start im Deckbau anpassen.", "Invalid Commander deck: {} of {} cards and {} commanders (required: exactly {} cards and 1 to 2 commanders). Adjust it in the builder before starting."),
    template("Die Regeln-Engine XMage unterstützt diese Karten noch nicht: {}", "The XMage rules engine does not support these cards yet: {}"),
    template("Das Kartenwissen der KI kennt diese Karten noch nicht: {}", "The AI card knowledge does not know these cards yet: {}"),
    [/^(Basis-Deck|Varianten-Deck): XMage unterstützt diese Karten noch nicht: (.*)$/, (_, prefix, cards) => `${prefix === "Basis-Deck" ? "Base deck" : "Variant deck"}: XMage does not support these cards yet: ${cards}`],
    [/^(Basis-Deck|Varianten-Deck): Das Piloten-Kartenwissen kennt diese Karten noch nicht: (.*)$/, (_, prefix, cards) => `${prefix === "Basis-Deck" ? "Base deck" : "Variant deck"}: Pilot card knowledge does not know these cards yet: ${cards}`],
    template("{}: XMage unterstützt diese Karten noch nicht: {}", "{}: XMage does not support these cards yet: {}"),
    template("{}: Das Piloten-Kartenwissen kennt diese Karten noch nicht: {}", "{}: Pilot card knowledge does not know these cards yet: {}"),
    template("Deck-Snapshot für Revision {} hat keine gültige deck_id.", "Deck snapshot for revision {} has no valid deck_id."),
    exactly("SIMULATED_RESULT: Tischgröße außerhalb der qualifizierten 4-Sitz-Spanne (nicht durch versiegelte Epoche gedeckt)", "SIMULATED_RESULT: table size outside the qualified 4-seat range (not covered by the sealed epoch)"),
    exactly("Engine ist nicht bereitgestellt", "The engine is not set up"),
    exactly("Java ist nicht installiert (Java 17 oder neuer).", "Java is not installed (Java 17 or newer)."),
    template("Die Engine-Datei fehlt: {}", "The engine file is missing: {}"),
    template("Java ist zu alt: gefunden wurde Version {}, nötig ist Java {} oder neuer.", "Java is too old: found version {}, Java {} or newer is needed."),
    template("Keine freie Serien-Kennung für {} nach {} Versuchen; keine Serie gestartet und nichts überschrieben", "No free series ID for {} after {} attempts; no series started and nothing overwritten"),
    // refusals of an experiment decision
    exactly("eine Alt-Serie ohne Plan kann nicht übernommen werden", "a legacy series without a plan cannot be adopted"),
    exactly("ein zurückgezogener Plan kann nicht entschieden werden", "a withdrawn plan cannot be decided"),
    exactly("Experiment ohne Variante", "experiment without a variant"),
    template("{} ist kein Stand des Decks {}", "{} is not a revision of deck {}"),
    template("main steht nicht mehr auf der Basis des Experiments ({}), sondern auf {}; nichts wurde überschrieben", "main is no longer at the base of the experiment ({}) but at {}; nothing was overwritten"),
    exactly("Experiment wurde inzwischen entschieden; nichts geändert", "The experiment has been decided in the meantime; nothing changed"),
    exactly("main hat sich inzwischen bewegt und steht nicht mehr auf der Basis; nichts wurde überschrieben", "main has moved and is no longer at the base; nothing was overwritten"),
    exactly("Experiment ist nicht entschieden, nichts zurückzunehmen", "The experiment is not decided, nothing to undo"),
    template("main steht nicht mehr auf der übernommenen Variante (jetzt {}); nichts wurde zurückgesetzt", "main is no longer at the adopted variant (now {}); nothing was reset"),
    exactly("Entscheidung wurde inzwischen geändert; nichts zurückgesetzt", "The decision has changed in the meantime; nothing reset"),
    exactly("main steht nicht mehr auf der übernommenen Variante; nichts zurückgesetzt", "main is no longer at the adopted variant; nothing reset"),
    exactly("Experiment wurde inzwischen geändert; nichts zurückgezogen", "The experiment has changed in the meantime; nothing withdrawn"),
    // the card outcomes of the games (card_outcomes.py, web.py)
    exactly("Gezogen-Raten sind expositionsverzerrt (gewonnene Partien sind länger); Gespielt-Raten überzeichnen Finisher. Entscheidend ist die Differenz mit CI, nicht die Roh-Rate.", "Rates for drawn cards are biased by exposure (won games are longer); rates for played cards overstate finishers. What counts is the difference with its CI, not the raw rate."),
    exactly("Studio-Spielprotokolle mit Mensch-Sitz (human_seats im Kopf)", "Studio game logs with a human seat (human_seats in the header)"),
    exactly("Partien ohne Pilot-Fingerabdruck (aus der Zeit vor dem Fingerabdruck) nennen an einem Deck-Stand verschiedene Pilot-Versionen. Ohne Fingerabdruck lassen sie sich nicht in Schichten je Pilot trennen, und Partien verschiedener Piloten werden nie zusammengezählt. Deshalb zeigt die Auswertung für dieses Deck gar keine Zahlen, auch nicht für die Schichten mit Fingerabdruck (unbekannt, nicht 0). Ausweg: die älteren Protokolle ohne Fingerabdruck aus dem Spiele-Ordner verschieben oder mit dem aktuellen Piloten neu spielen; danach zeigt die Auswertung jeden Fingerabdruck als eigene Schicht.", "Games without a pilot fingerprint (from before the fingerprint existed) name different pilot versions on one deck revision. Without a fingerprint they cannot be split into strata per pilot, and games of different pilots are never counted together. So the analysis shows no figures at all for this deck, not even for the strata with a fingerprint (unknown, not 0). Way out: move the older logs without a fingerprint out of the games folder or play again with the current pilot; then the analysis shows each fingerprint as a stratum of its own."),
    // the throughput of the cost table (plan_cost.py, paired_series.py)
    exactly("Paired: ungemessen", "Paired: not measured"),
    template("gemessen: {} Partien/h (lokaler Store, {} Sitze, {} Worker, {} Partien/JVM, Pin {}, Bridge {}, n={} Partien aus {} Serie)", "measured: {} games/h (local store, {} seats, {} workers, {} games/JVM, pin {}, bridge {}, n={} games from {} series)"),
    template("gemessen: {} Partien/h (lokaler Store, {} Sitze, {} Worker, {} Partien/JVM, Pin {}, Bridge {}, n={} Partien aus {} Serien)", "measured: {} games/h (local store, {} seats, {} workers, {} games/JVM, pin {}, bridge {}, n={} games from {} series)"),
    // the label of a checked-in deck file (decks.py)
    template("{} (Repo-Stand)", "{} (repository version)"),
    // refusals to resume a series
    resume("Fortschritt {} liegt außerhalb des Plans", "progress {} lies outside the plan"),
    resume("Gegner-Snapshot {} fehlt", "opponent snapshot {} is missing"),
    resume("Fortschrittsdatei Zeile {} kein Datensatz", "progress file line {} is not a record"),
    resume("Fortschrittsdatei Zeile {} ungültig", "progress file line {} is invalid"),
    resume("Fortschrittsdatei Zeile {} nicht lesbar", "progress file line {} is not readable"),
    resume("Fortschritt {} hat Exposure und Fehler zugleich", "progress {} has both an exposure and an error"),
    resume("Fortschritt {} ist weder Exposure noch gültiger Fehler", "progress {} is neither an exposure nor a valid error"),
    resume("Widersprüchlicher doppelter Fortschritt {}", "contradicting duplicate progress {}"),
    resume("Mehrdeutige Deck-Snapshots für Serie {}", "ambiguous deck snapshots for series {}"),
    resume("pod fehlt in Serie {}", "pod is missing in series {}"),
    resume("Ungültige opponent_ids in Serie {}", "invalid opponent_ids in series {}"),
    resume("Gegner-Deck-IDs in Serie {} weichen ab", "opponent deck IDs differ in series {}"),
    resume("seed_plan fehlt in Serie {}", "seed_plan is missing in series {}"),
    resume("Ungültiger seed_plan in Serie {}", "invalid seed_plan in series {}"),
    resume("Sitzanzahl ({}) weicht vom seed_plan ({}) ab", "seat count ({}) differs from the seed_plan ({})"),
    resume("Sitzanzahl ({}) weicht von den gespielten Partien ({} Sitze) ab", "seat count ({}) differs from the played games ({} seats)"),
    resume("Sitzanzahl der gespielten Partien in Serie {} nicht lesbar", "seat count of the played games in series {} is not readable"),
    resume("tested_seats ungültig in Serie {}", "tested_seats invalid in series {}"),
    resume("budget_pairs fehlt in Serie {}", "budget_pairs is missing in series {}"),
    resume("budget_pairs übersteigt die geplanten Einheiten in Serie {}", "budget_pairs exceeds the planned units in series {}"),
    resume("look_every_pairs fehlt in Serie {}", "look_every_pairs is missing in series {}"),
    resume("threshold_pp fehlt in Serie {}", "threshold_pp is missing in series {}"),
    resume("significance_level fehlt in Serie {}", "significance_level is missing in series {}"),
    resume("Doppelte Spiel-ID {} im Fortschritt", "duplicate game ID {} in the progress"),
    resume("Snapshot-Revision {} weicht von {} ab", "snapshot revision {} differs from {}"),
    resume("Gegner-Snapshot-Revision {} weicht von {} ab", "opponent snapshot revision {} differs from {}"),
    resume("Fortschritt {} verletzt die Plan-Identität ({})", "progress {} breaks the plan identity ({})", "Fortschritt {} verletzt die Plan-Identität ({}, nicht fortsetzbar)"),
    template("opponent_deck_ids fehlt in Serie {} (Alt-Serie ohne Gegner-Bindung, nicht fortsetzbar)", "opponent_deck_ids is missing in series {} (legacy series without bound opponents, cannot be resumed)"),
    template("Bridge-JAR-SHA weicht ab ({} != {}, nicht fortsetzbar)", "bridge JAR SHA differs ({} != {}, cannot be resumed)"),
    template("Serie {} nennt ihre Gegner nicht (vor #1658 gestartet, ihre Partien liefen gegen einen Ersatz-Tisch); nicht fortsetzbar, bitte neu starten", "Series {} does not name its opponents (started before #1658, its games ran against a substitute table); it cannot be resumed, start it again"),
    [/^(.+) \(nicht fortsetzbar\)$/, (_, rest) => `${part(rest)} (cannot be resumed)`],
  ];
  function serverSentenceEnglish(text) {
    for (const [pattern, sentence] of SERVER_SENTENCES_EN) if (pattern.test(text)) return text.replace(pattern, sentence);
    // several reasons in one refusal: worded one by one, and only when each of them is known
    const reasons = text.split("; ");
    if (reasons.length > 1 && reasons.every((reason) => SERVER_SENTENCES_EN.some(([pattern]) => pattern.test(reason)))) {
      return reasons.map(serverSentenceEnglish).join("; ");
    }
    return text;
  }
  function englishError(error) {
    const detail = error && error.detail !== undefined ? error.detail : error && error.message !== undefined ? error.message : String(error);
    if (Array.isArray(detail)) return detail.map(pydanticSentenceEnglish).join(" ");
    const text = String(detail);
    for (const [pattern, sentence] of KNOWN_EN) if (pattern.test(text)) return sentence;
    if (workspacePageEnglish()) {
      for (const [pattern, sentence] of WORKSPACE_ERRORS_EN) if (pattern.test(text)) return text.replace(pattern, sentence);
      return serverSentenceEnglish(text); // unmapped server details stay as they are
    }
    return text; // Preserve original source text and as-yet unmapped server details.
  }
  // Shared per-page GET cache for /api/status and /api/layers: mountBar, dataState and page
  // modules ask for the same snapshot concurrently; failures evict so retries work cleanly.
  const sharedGetCache = new Map();
  const isSharedGetPath = (path) => path === "/api/status" || path === "/api/layers" || path.startsWith("/api/layers?");
  function clearSharedCache() { sharedGetCache.clear(); }
  // The same fetch wrapper for every page: errors carry the server detail for germanError.
  function request(path, method = "GET", body) {
    const cacheable = method === "GET" && body === undefined && isSharedGetPath(path);
    if (cacheable && sharedGetCache.has(path)) return sharedGetCache.get(path);
    const run = (async () => {
      const options = { method, headers: { "X-Studio": "1" } };
      if (body !== undefined) { options.headers["Content-Type"] = "application/json"; options.body = JSON.stringify(body); }
      let response;
      try { response = await fetch(path, options); } catch (error) { const failure = new Error("Failed to fetch"); failure.detail = "Failed to fetch"; throw failure; }
      if (!response.ok) {
        let detail = response.statusText;
        try { detail = (await response.json()).detail || detail; } catch (error) { /* keep status text */ }
        const failure = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
        failure.detail = detail;
        failure.status = response.status;
        throw failure;
      }
      return response.json();
    })();
    if (!cacheable) return run;
    const tracked = run.catch((error) => {
      if (sharedGetCache.get(path) === tracked) sharedGetCache.delete(path);
      throw error;
    });
    sharedGetCache.set(path, tracked);
    return tracked;
  }

  // ---------- busy buttons ----------
  async function busy(button, work) {
    if (button) { button.disabled = true; button.classList.add("busy"); button.setAttribute("aria-busy", "true"); }
    try { return await work(); } finally {
      if (button) { button.disabled = false; button.classList.remove("busy"); button.removeAttribute("aria-busy"); }
    }
  }
  const loading = (text = workspaceText("Loading …", "lädt …")) => el("div", { class: "loading", role: "status" }, el("span", { class: "spinner", "aria-hidden": "true" }), text);
  const skeleton = (lines = 6) => el("div", { class: "skeleton-box", "aria-hidden": "true" }, Array.from({ length: lines }, () => el("div", { class: "skeleton" })));

  // ---------- number display ----------
  // Localized decimal separator and grouping; keep the typographic minus (\u2212).
  // null, undefined and "" are unknown, never 0.
  function _formatNumber(n, opts) {
    const abs = Math.abs(n);
    const formatted = abs.toLocaleString(workspaceText("en-US", "de-DE"), opts);
    if (n < 0 && /[1-9]/.test(formatted)) return `\u2212${formatted}`;
    return formatted;
  }
  function num(value, digits = 0) {
    if (value === null || value === undefined || value === "") return unknownValue();
    const n = Number(value);
    if (!Number.isFinite(n)) return unknownValue();
    return _formatNumber(n, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  // value is a fraction (0.253 -> "25,3 %").
  function pct(value, digits = 1) {
    if (value === null || value === undefined || value === "") return unknownValue();
    const n = Number(value);
    return Number.isFinite(n) ? `${num(100 * n, digits)}${workspaceText("%", " %")}` : unknownValue();
  }
  // Like num(), but trailing zeros are dropped: 33 -> "33", 31.5 -> "31,5", 0.25 -> "0,25".
  // For measured spans and weights whose natural precision varies per value.
  function numFlex(value, digits = 2) {
    if (value === null || value === undefined || value === "") return unknownValue();
    const n = Number(value);
    if (!Number.isFinite(n)) return unknownValue();
    return _formatNumber(n, { maximumFractionDigits: digits });
  }
  function numSig(value, sigDigits = 4) {
    if (value === null || value === undefined || value === "") return unknownValue();
    const n = Number(value);
    if (!Number.isFinite(n)) return unknownValue();
    return _formatNumber(n, { maximumSignificantDigits: sigDigits });
  }
  // Simulator readiness codes (deck_readiness.CardReadinessStatus) in plain German.
  // The raw code is data, not UI text; unknown codes stay "unbekannt", never a guess.
  const SIM_STATUS_LABELS = {
    OK: "bereit",
    NO_CARD_FACTS: "keine Simulator-Kartendaten",
    KNOWN_MISSING_IN_XMAGE: "Engine kennt die Karte nicht",
    NO_PILOT_KNOWLEDGE: "Piloten kennen die Karte nicht",
    UNKNOWN: "unbekannt",
  };
  const SIM_STATUS_LABELS_EN = {
    OK: "ready",
    NO_CARD_FACTS: "no simulator card data",
    KNOWN_MISSING_IN_XMAGE: "the engine does not know this card",
    NO_PILOT_KNOWLEDGE: "the pilots do not know this card",
    UNKNOWN: "unknown",
  };
  function simStatusLabel(status) {
    return workspaceText(SIM_STATUS_LABELS_EN, SIM_STATUS_LABELS)[status] || unknownValue();
  }

  // ---------- number inputs with limits ----------
  // Every numeric field gets min, max and step; a typed value is clamped on leaving the field.
  function limitNumber(input, min, max, step = 1) {
    input.min = String(min); input.max = String(max); input.step = String(step);
    input.addEventListener("change", () => {
      if (input.value.trim() === "") return;
      const number = Number(input.value);
      if (!Number.isFinite(number)) { input.value = ""; return; }
      const clamped = Math.min(max, Math.max(min, number));
      if (clamped !== number) { input.value = String(clamped); toast(workspaceText(
        `Value adjusted to ${numFlex(clamped, 4)} (allowed: ${numFlex(min, 4)} to ${numFlex(max, 4)}).`,
        `Der Wert wurde auf ${numFlex(clamped, 4)} gesetzt (erlaubt: ${numFlex(min, 4)} bis ${numFlex(max, 4)}).`
      )); }
    });
    return input;
  }

  // ---------- area bar ----------
  function mountBar() {
    const page = location.pathname.split("/").pop() || "index.html";
    const here = page === "partie.html" ? "spielen.html" : page; // the game itself belongs to the area "Play"
    for (const link of document.querySelectorAll("#areas a")) {
      if (link.getAttribute("href") === here) link.setAttribute("aria-current", "page");
    }
    const bar = document.getElementById("brand");
    if (bar && typeof StudioCommander !== "undefined" && !document.getElementById("commander-badge")) {
      const badge = el("span", { id: "commander-badge", class: "commander-badge", title: StudioCommander.current }, StudioCommander.shortName(StudioCommander.current));
      const portrait = el("img", { alt: "", referrerpolicy: "no-referrer", src: `/img/by-name?optional=true&name=${encodeURIComponent(StudioCommander.current)}` });
      const face = el("span", { class: "commander-face", "aria-hidden": "true" }, portrait);
      portrait.addEventListener("error", () => { portrait.hidden = true; });
      badge.prepend(face);
      const select = document.getElementById("commander-select");
      const status = bar.querySelector(".shell-status-wrap");
      if (select && select.closest("label")) select.closest("label").before(badge); else if (status) status.after(badge); else bar.append(badge);
    }
    const toggle = document.getElementById("theme-toggle");
    if (toggle) {
      const paint = () => {
        const dark = effectiveTheme() === "dark";
        const T = texts().theme;
        toggle.textContent = dark ? T.light : T.dark;
        toggle.title = dark ? T.toLight : T.toDark;
      };
      toggle.addEventListener("click", () => {
        const next = effectiveTheme() === "dark" ? "light" : "dark";
        applyTheme(next); remember(THEME_KEY, next); paint();
      });
      paint();
    }
    mountStatusChip(bar);
  }
  // The one status chip of the shell (shell.js builds the markup): bridge/qualification state and the
  // data-gap notice share it; the popover keeps the full, truthful texts reachable. The chip text is
  // never empty, and BRIDGE_AHEAD_OF_QUALIFICATION shows as "nicht qualifiziert" with the raw code in the title.
  function mountStatusChip(bar) {
    const chip = document.getElementById("shell-status");
    const pop = document.getElementById("shell-pop");
    if (!bar || !chip || !pop) return;
    const tones = { idle: 0, good: 1, warn: 2, bad: 3 };
    const parts = { bridge: "idle", data: "idle" };
    const paintTone = () => chip.setAttribute("data-tone", Object.values(parts).sort((x, y) => tones[y] - tones[x])[0]);
    const setOpen = (open) => { pop.hidden = !open; chip.setAttribute("aria-expanded", String(open)); };
    chip.addEventListener("click", () => setOpen(pop.hidden));
    document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !pop.hidden) { setOpen(false); chip.focus(); } });
    document.addEventListener("click", (event) => { if (!pop.hidden && !event.target.closest(".shell-status-wrap")) setOpen(false); });

    // the data-gap notice moves into the popover (the tier list keeps its own copy inside its method panel)
    const host = document.getElementById("data-state");
    const gap = document.getElementById("shell-gap");
    const dataSection = document.getElementById("shell-pop-data");
    if (host && gap && dataSection && !host.closest("#method-panel")) {
      dataSection.hidden = false;
      dataSection.append(host);
      const sync = () => {
        const summary = host.querySelector("details.datastate > summary");
        const missingCount = summary?.getAttribute("data-missing-layers");
        const totalCount = summary?.getAttribute("data-total-layers");
        const hasCounts = missingCount != null && totalCount != null;
        const missing = hasCounts && Number(missingCount) > 0;
        gap.hidden = !missing;
        gap.textContent = missing ? workspaceText(
          `Data: ${num(Number(missingCount))} of ${num(Number(totalCount))} layers empty`,
          `Daten: ${num(Number(missingCount))} von ${num(Number(totalCount))} leer`
        ) : "";
        parts.data = missing ? "warn" : "idle";
        paintTone();
      };
      new MutationObserver(sync).observe(host, { childList: true, subtree: true, characterData: true });
      sync();
    }

    const showBridgeStatus = async () => {
      if (document.documentElement.dataset?.guest === "1") return; // a guest has no Studio status
      const text = document.getElementById("shell-status-text");
      const detail = document.getElementById("shell-pop-bridge-text");
      // An unreadable status stays visibly unknown, never "loading" forever and never "sealed".
      const unknown = () => {
        if (text) text.textContent = texts().bridge.unknown;
        if (detail) detail.textContent = texts().bridge.unknown;
      };
      try {
        const status = await request("/api/status");
        const qual = status && status.bridge_qualification;
        if (!qual || !qual.status) { unknown(); return; }
        const B = texts().bridge;
        const state = String(qual.status);
        let tone = "warn";
        let label = state;
        let short = state;
        if (state === "ALIGNED_WITH_SEALED_EPOCH") {
          tone = "good";
          label = B.sealed(qual.sealed_epoch);
          short = B.sealedShort;
        } else if (state === "BRIDGE_AHEAD_OF_QUALIFICATION") {
          label = B.ahead;
          short = B.aheadShort;
        } else {
          tone = "bad";
          label = `Bridge: ${state}`;
          short = label;
        }
        const explain = state === "BRIDGE_AHEAD_OF_QUALIFICATION" ? B.aheadExplain : null;
        const tip = [state === "BRIDGE_AHEAD_OF_QUALIFICATION" ? B.rawCode(state) : null, qual.reason, qual.sealed_epoch ? B.sealedEpoch(qual.sealed_epoch) : null].filter(Boolean).join(" · ");
        text.replaceChildren(el("span", { id: "bridge-qualification-pill", title: [explain, tip].filter(Boolean).join(" — ") || label }, el("span", { class: "pill-long" }, label), el("span", { class: "pill-short" }, short)));
        detail.replaceChildren(...kids(label, explain ? el("span", { class: "shell-pop-reason" }, ` ${explain}`) : null, tip ? el("span", { class: "shell-pop-reason" }, ` ${tip}`) : null));
        parts.bridge = tone;
        paintTone();
      } catch (error) { unknown(); /* status endpoint is optional in isolated views */ }
    };
    void showBridgeStatus();
  }
  document.addEventListener("DOMContentLoaded", mountBar);

  // ---------- data state: which layers are there, which are missing ----------
  const STATUS_TEXT = { COMPLETE: "vollständig", PARTIAL: "teilweise", MISSING: "fehlt", PRESENT: "vorhanden", NOT_PROVIDED: "nicht angegeben" };
  const STATUS_TEXT_EN = { COMPLETE: "complete", PARTIAL: "partial", MISSING: "missing", PRESENT: "present", NOT_PROVIDED: "not provided" };
  const SOURCE_LAYER_EN = new Map([
    ["Quelldecks", "Source decks"], ["EDHREC Themen", "EDHREC themes"], ["Universum-Kohorten", "Universe cohorts"],
    ["Scryfall-Fakten", "Scryfall facts"], ["Rollen", "Roles"], ["Sammlung", "Collection"], ["Weitere Quellen", "Other sources"],
  ]);
  const DATA_LAYER_EN = new Map([
    ["inventory", "Collection inventory"], ["scryfall", "Card facts (Scryfall)"], ["roles", "Roles"], ["rulings", "Rulings"],
    ["corpus", "Corpus (all decks)"], ["observations", "EDHREC observations (themes)"], ["playgroup", "Playgroup atlas"],
    ["decklists", "Source decks (deck lists)"], ["marks", "Marks"],
  ]);
  const sourceLayerLabel = (label) => workspaceEnglish() ? (SOURCE_LAYER_EN.get(label) ?? label) : label;
  const dataLayerLabel = (item) => workspaceEnglish() ? (DATA_LAYER_EN.get(item.key) ?? item.layer) : item.layer;
  function importCommandLabel(command) {
    if (!workspaceEnglish() || typeof command !== "string") return command;
    return command.replaceAll("<Datei>", "<file>").replaceAll("<Ordner>", "<folder>")
      .replaceAll("<Scryfall-Datei>", "<Scryfall file>").replaceAll("<Sammlung.xlsx>", "<collection.xlsx>");
  }
  async function dataState(host, commander, { onlyWhenMissing = true, only = null } = {}) {
    const t = workspaceText;
    const of = t("of", "von");
    const to = t("to", "bis");
    const coverageHeading = t("Data coverage", "Datenstand");
    const dateNote = t(
      "Dates come from the import (filename or supplied date), not from reading the source. If the store has no date, none is assumed.",
      "Datum wie beim Import eingetragen (Dateiname oder Vorgabe), nicht aus dem Inhalt geprüft. Wo kein Datum im Store steht, wird keines angenommen."
    );
    const [overview, status] = await Promise.all([
      request(`/api/layers?commander=${encodeURIComponent(commander)}`).catch(() => null),
      request("/api/status").catch(() => null),
    ]);
    if (!overview) { host.replaceChildren(); return; }
    // ``only`` limits the check to the named layer keys (the tier list needs just the sources of the index)
    const missing = overview.layers.filter((layer) => layer.status === "MISSING" && (!only || only.includes(layer.key)));
    const freshness = status && status.freshness ? status.freshness : null;
    const layers = status && Array.isArray(status.source_layers) ? status.source_layers : [];
    if (onlyWhenMissing && !missing.length && !layers.length) { host.replaceChildren(); return; }
    // One line per source layer: "n datiert von N", the real oldest/newest date, or the neutral text.
    const layerLine = (layer) => {
      const range = layer.dated
        ? (layer.oldest === layer.newest ? layer.oldest : `${layer.oldest} ${to} ${layer.newest}`)
        : (workspaceEnglish() ? "No date recorded in the store" : (layer.undated_note || "Datum nicht im Store"));
      const ident = layer.with_identifier ? `, ${num(layer.with_identifier, 0)} ${t("with an identifier only", "nur mit Kennung")}` : "";
      return el("tr", {}, el("td", {}, sourceLayerLabel(layer.layer)), el("td", { class: "num" }, `${num(layer.dated, 0)} ${of} ${num(layer.sources, 0)}`), el("td", {}, `${range}${ident}`));
    };
    const short = StudioCommander.shortName(commander);
    // The date table counts the sources of the whole store: no source row names a commander.
    const layerTable = () => el("div", { class: "table-wrap" },
      el("p", { class: "note" }, t(
        `Source dates cover the whole store, across all commanders (not only ${short}).`,
        "Quellenstand: gezählt im ganzen Store, alle Commander zusammen (nicht nur für " + short + ")."
      )),
      el("table", {},
        el("thead", {}, el("tr", {}, t(["Source layer (whole store)", "Dated", "Source date"], ["Quellschicht (ganzer Store)", "datiert", "Stand (Datum)"]).map((label, index) => el("th", { class: index === 1 ? "num" : "" }, label)))),
        el("tbody", {}, layers.map(layerLine))));
    if (onlyWhenMissing && !missing.length) {
      const span = freshness && freshness.newest_snapshot
        ? `${t("Source dates for the whole store:", "Quellenstand im ganzen Store:")} ${freshness.oldest_snapshot && freshness.oldest_snapshot !== freshness.newest_snapshot ? `${freshness.oldest_snapshot} ${to} ${freshness.newest_snapshot}` : freshness.newest_snapshot} (${num(freshness.with_snapshot_date, 0)} ${of} ${num(freshness.total_sources, 0)} ${t("sources dated", "Quellen datiert")}${freshness.with_identifier ? `, ${num(freshness.with_identifier, 0)} ${t("with an identifier only", "nur mit Kennung")}` : ""})`
        : coverageHeading;
      host.replaceChildren(el("details", { class: "datastate" },
        el("summary", {}, span),
        layerTable(),
        el("p", { class: "note" }, dateNote)));
      return;
    }
    // What a layer counts: this commander's own rows, the rows AND coverage of every commander
    // (corpus, EDHREC views), or facts about cards (rows: the whole store; coverage: this pool).
    const SCOPE_TEXT = { commander: short, all_commanders: t("All commanders (rows and coverage)", "alle Commander (Zeilen und Abdeckung)"), card_facts: t("Card facts: rows in the store", "Kartenfakten: Zeilen im Store") };
    const rowsScope = (layer) => SCOPE_TEXT[layer.rows_scope] || unknownValue();
    const rows = overview.layers.map((layer) => el("tr", {},
      el("td", {}, dataLayerLabel(layer)),
      el("td", { class: "num" }, num(layer.rows, 0)),
      el("td", {}, rowsScope(layer)),
      el("td", { class: "num" }, layer.pool === null ? unknownValue() : `${num(layer.covered, 0)} ${of} ${num(layer.pool, 0)}`),
      el("td", {}, el("span", { class: `badge status-${layer.status}` }, t(STATUS_TEXT_EN, STATUS_TEXT)[layer.status] || layer.status)),
      el("td", {}, layer.status === "MISSING" ? el("code", { class: "cmd" }, importCommandLabel(layer.command)) : "")));
    const byKey = (key) => overview.layers.find((layer) => layer.key === key);
    const ownDecks = byKey("decklists");
    const storeDecks = status && Number.isInteger(status.source_decks) ? status.source_decks : (byKey("corpus") ? byKey("corpus").rows : null);
    const decksLine = ownDecks && storeDecks !== null
      ? t(
        ` Source decks in the store (all commanders, including duplicates): ${num(storeDecks, 0)} · linked to ${short} (duplicates removed): ${num(ownDecks.rows, 0)}.`,
        ` Quelldecks im Store (alle Commander zusammen, mit Duplikaten): ${num(storeDecks, 0)} · an ${short} gebunden (ohne Duplikate): ${num(ownDecks.rows, 0)}.`
      )
      : "";
    const tamDrive = missing.some((layer) => String(layer.command || "").includes("import_tam_drive"));
    // Open only when nothing to build with is there (collection, card facts); a missing deck-list or signal layer is a note, not a stop.
    // (The tier list asks for ``only`` the layers of its index and keeps the deck lists as one of them: no deck lists, no index.)
    const stop = only ? ["inventory", "scryfall", "decklists"] : ["inventory", "scryfall"];
    const essential = missing.some((layer) => stop.includes(layer.key));
    host.replaceChildren(el("details", { class: "datastate", open: essential },
      el("summary", { "data-missing-layers": String(missing.length), "data-total-layers": String(overview.layers.length) }, missing.length ? t(
        `Data missing: ${num(missing.length, 0)} of ${num(overview.layers.length, 0)} layers are empty`,
        `Es fehlen Daten: ${num(missing.length, 0)} von ${num(overview.layers.length, 0)} Schichten sind leer`
      ) : coverageHeading),
      el("p", { class: "note" }, t(
        `Pool and coverage are for ${short}. An empty layer means no observations, not a weak card. ${overview.pool_size === null ? "This commander is not in the collection. Import the collection first." : `Card pool: ${num(overview.pool_size, 0)} cards.`}${freshness && freshness.newest_snapshot ? ` Newest source date in the store: ${freshness.newest_snapshot}.` : ""}${decksLine}`,
        `Pool und Abdeckung gezählt für ${short}. Eine leere Schicht ist keine schwache Karte, sondern fehlende Beobachtung. ${overview.pool_size === null ? "Der Commander steht nicht in der Sammlung: zuerst die Sammlung importieren." : `Kartenpool: ${num(overview.pool_size, 0)} Karten.`}${freshness && freshness.newest_snapshot ? ` Neuester Quellenstand im Store: ${freshness.newest_snapshot}.` : ""}${decksLine}`
      )),
      layers.length ? layerTable() : null,
      el("div", { class: "table-wrap" }, el("table", {},
        el("thead", {}, el("tr", {}, t(["Layer", "Rows", "Counted across", `${short} pool covered`, "Status", "Import command"], ["Schicht", "Zeilen", "Gezählt über", `Pool von ${short} abgedeckt`, "Stand", "Befehl zum Importieren"]).map((label, index) => el("th", { class: index === 1 || index === 3 ? "num" : "" }, label)))),
        el("tbody", {}, rows))),
      missing.some((layer) => layer.key.startsWith("signal:")) ? el("p", { class: "note" }, t("Import usage data (EDHREC, tournament lists, combos): ", "Nutzungsdaten (EDHREC, Turnierlisten, Kombos) laden: "), el("code", { class: "cmd" }, importCommandLabel(overview.signals_command))) : null,
      tamDrive ? el("p", { class: "note" }, t("Tam’s decks and EDHREC views come from local Drive files, not import-all. Run scripts/import_tam_drive.py from the repository with --tam91-dir, --tam381-dir, or --edhrec78-dir as needed. If COMMANDER_LAB_STUDIO_DATA and COMMANDER_LAB_OWNER_DATA are both unset, add --db with the Studio data folder used by --data.", "Die Decks und EDHREC-Ansichten von Tam kommen aus den lokal geladenen Drive-Dateien (scripts/import_tam_drive.py, aus dem Repo-Ordner mit --tam91-dir, --tam381-dir und/oder --edhrec78-dir), nicht aus import-all. Ohne gesetzte Umgebungsvariable COMMANDER_LAB_STUDIO_DATA (oder COMMANDER_LAB_OWNER_DATA) kommt --db \"<Datenordner>\" hinzu (der Ordner, den das Studio mit --data benutzt).")) : null,
      el("p", { class: "note" }, t(
        `Import all files in one command: ${overview.doc}. On Windows, put --data "$env:LOCALAPPDATA\\CommanderStudio" before import-all.`,
        `Ein Aufruf mit allen Dateien: ${overview.doc}. Unter Windows kommt vor „import-all“ die Option --data "$env:LOCALAPPDATA\\CommanderStudio".`
      ))));
  }

  function sanitizeTechnicalText(raw) {
    if (raw === null || raw === undefined) return "";
    let text = String(raw).trim();
    text = text.replace(/\s*\(diagnostics sha256:[^)]+\)/gi, "");
    text = text.replace(/\bsha256:[0-9a-f]{12,64}\b/gi, "");
    return text.trim();
  }

  function mapFailureReason(codeOrMessage) {
    const R = texts().reason;
    const text = String(codeOrMessage || "").trim();
    if (!text) return R.unknown;
    if (/DECISION_TIMEOUT/i.test(text)) return R.decisionTimeout;
    if (/BRIDGE_TIMEOUT|TimeLimit/i.test(text)) return R.engineTimeout;
    if (/BRIDGE_ERROR|ENGINE_FAILURE|BRIDGE_CLOSED|BRIDGE_EXITED|BRIDGE_UNUSABLE|XMAGE_FULL_GAME_FAILED|EngineError|WorkerExited/i.test(text)) return R.engineError;
    if (/start_failed|Start fehlgeschlagen/i.test(text)) return R.startFailed;
    if (/100 Karten|Commander-Deck|deck_size|commander_count/i.test(text)) return R.deckValidation;
    if (/abgebrochen|cancelled/i.test(text)) return R.cancelled;
    if (/^unbekannt$/i.test(text)) return R.unknown;
    return sanitizeTechnicalText(text).split(/\r?\n/)[0].slice(0, 80) || R.error;
  }

  // Error faces (P1): every failure class gets one plain-language sentence (per page language,
  // from the shared tables above), its consequence and the next step as a button. Diagnostics
  // (class, diagnostics hash, raw output, paths) never appear in the sentence; they travel in
  // the collapsible details, which are always present. An unknown class falls back to the
  // generic face with the raw class named in the details — no invented mapping. A free-text
  // server message without a class still passes through the shared germanError/englishError
  // mapper (that wording layer belongs to every page, not to this taxonomy).
  function classifyError(input, opts = {}) {
    const context = opts && opts.context ? opts.context : "generic";
    let rawCode = "";
    let rawMessage = "";
    let rawDetails = "";
    let cancelled = false;
    if (input && typeof input === "object" && !(input instanceof Error)) {
      rawCode = String(input.failure_class || input.code || input.status || "").trim();
      rawMessage = String(input.failure_message || input.error || input.detail || input.message || "").trim();
      rawDetails = String(input.stdout || input.traceback || "").trim();
      cancelled = input.status === "cancelled";
    } else if (input instanceof Error) {
      rawMessage = String(input.detail !== undefined ? input.detail : input.message || "").trim();
      rawCode = input.status ? `HTTP ${input.status}` : "";
    } else {
      rawMessage = String(input || "").trim();
    }
    const sanitizedMsg = sanitizeTechnicalText(rawMessage);
    const combined = [rawCode, rawMessage, rawDetails].filter(Boolean).join("\n");
    const looksLikeTrace = /Traceback \(most recent call last\):|\.py", line \d+|\/home\/|[A-Z]:\\|\(diagnostics sha256:/i.test(combined);
    const hashMatch = /(?:diagnostics\s+)?sha256:([0-9a-f]{12,64})/i.exec(combined);
    // The details always name the class and carry the diagnostics hash when one was reported;
    // raw output (traceback, paths) belongs here and only here. The details are identical in
    // both languages: code, hash and raw output carry no page language.
    const buildDetails = (code, extra = []) => {
      const lines = [`Code: ${code}`];
      if (hashMatch) lines.push(`Diagnostics sha256: ${hashMatch[1]}`);
      for (const line of extra) if (line) lines.push(line);
      if (rawDetails) lines.push(rawDetails);
      else if (looksLikeTrace && rawMessage) lines.push(rawMessage);
      return lines.join("\n");
    };
    const T = texts();
    const batch = context === "batch";
    const stepPrimary = batch
      ? { action: "retry", label: T.action.retrySeries, primary: true }
      : context === "game" || context === "start"
        ? { action: "newGame", label: T.action.newGame, primary: true }
        : { action: "retry", label: T.action.retry, primary: true };
    const stepSecondary = batch
      ? { action: "build", label: T.action.build }
      : context === "game" || context === "start"
        ? { action: "gamesList", label: T.action.gamesList }
        : null;
    const stepDelete = context === "game" ? { action: "deleteGame", label: T.action.deleteGame } : null;
    const steps = (...list) => list.filter(Boolean);

    if (input && typeof input === "object" && input.game_reached_engine_end === true && input.shutdown_disposition) {
      const uncredited = Array.isArray(input.uncredited_winner_seats) ? input.uncredited_winner_seats : [];
      const extra = uncredited.length ? T.unclean.seats(uncredited.map((s) => T.seat(s + 1)).join(", ")) : "";
      return {
        code: "UNCLEAN_SHUTDOWN",
        title: T.unclean.title,
        sentence: T.unclean.sentence(extra),
        consequence: T.unclean.consequence,
        nextSteps: steps(stepPrimary, stepSecondary),
        details: buildDetails("UNCLEAN_SHUTDOWN", rawDetails ? [] : [`shutdown_disposition: ${input.shutdown_disposition}`]),
      };
    }

    if (/DECISION_TIMEOUT/i.test(combined)) {
      return {
        code: "DECISION_TIMEOUT",
        title: T.decisionTimeout.title,
        sentence: T.decisionTimeout.sentence,
        consequence: batch ? T.decisionTimeout.batch : T.decisionTimeout.game,
        nextSteps: steps(stepPrimary, stepSecondary),
        details: buildDetails("DECISION_TIMEOUT"),
      };
    }

    if (/BRIDGE_TIMEOUT|TimeLimit/i.test(combined)) {
      return {
        code: "BRIDGE_TIMEOUT",
        title: T.bridgeTimeout.title,
        sentence: T.bridgeTimeout.sentence,
        consequence: batch ? T.bridgeTimeout.batch : T.bridgeTimeout.game,
        nextSteps: steps({ action: "retry", label: T.action.retry, primary: true }, stepSecondary),
        details: buildDetails("BRIDGE_TIMEOUT"),
      };
    }

    if (/BRIDGE_ERROR|ENGINE_FAILURE|BRIDGE_CLOSED|BRIDGE_EXITED|BRIDGE_UNUSABLE|XMAGE_FULL_GAME_FAILED|EngineError|WorkerExited/i.test(combined)) {
      return {
        code: "BRIDGE_ERROR",
        title: T.bridgeError.title,
        sentence: T.bridgeError.sentence,
        consequence: batch ? T.bridgeError.batch : T.bridgeError.game,
        nextSteps: steps(stepPrimary, stepDelete, stepSecondary),
        details: buildDetails("BRIDGE_ERROR"),
      };
    }

    if (/Ungültiges Commander-Deck|100 Karten|Commander-Deck braucht|unterstützt diese Karten noch nicht|kennt diese Karten noch nicht/i.test(combined)) {
      const cleanSentence = sanitizeTechnicalText(rawMessage.split(/Traceback/i)[0]).trim();
      return {
        code: "VALIDATION",
        title: T.validation.title,
        sentence: cleanSentence || T.validation.sentence,
        consequence: T.validation.consequence,
        nextSteps: [
          { action: "build", label: T.action.build, primary: true },
        ],
        details: buildDetails("VALIDATION", sanitizedMsg && sanitizedMsg !== cleanSentence ? [sanitizedMsg] : []),
      };
    }

    // BRIDGE_START_FAILED is its own public code (the bridge process never came up — it could
    // not be launched at all). It needs this explicit entry before the generic rule below:
    // that rule's start_failed substring would otherwise catch it by accident and reuse the
    // START_FAILED face, whose sentence blames the deck instead of the engine start.
    if (/BRIDGE_START_FAILED/i.test(combined)) {
      return {
        code: "BRIDGE_START_FAILED",
        title: T.bridgeStartFailed.title,
        sentence: T.bridgeStartFailed.sentence,
        consequence: batch ? T.bridgeStartFailed.batch : T.bridgeStartFailed.game,
        nextSteps: steps(stepPrimary, stepDelete, stepSecondary),
        details: buildDetails("BRIDGE_START_FAILED"),
      };
    }

    if (/start_failed|Start fehlgeschlagen/i.test(rawCode) || (/Traceback/i.test(combined) && context !== "network")) {
      return {
        code: "START_FAILED",
        title: T.startFailed.title,
        sentence: T.startFailed.sentence,
        consequence: T.startFailed.consequence,
        nextSteps: steps(
          { action: "build", label: T.action.checkDeck, primary: true },
          stepDelete,
          stepSecondary
        ),
        details: buildDetails("START_FAILED", rawDetails || looksLikeTrace ? [] : [sanitizedMsg]),
      };
    }

    if (/Failed to fetch|NetworkError|Load failed|Verbindung zum Studio|timeout/i.test(combined) || context === "network") {
      return {
        code: "NETWORK",
        title: T.network.title,
        sentence: T.network.sentence,
        consequence: batch ? T.network.batch : T.network.game,
        nextSteps: steps({ action: "retry", label: T.action.retry, primary: true }, stepSecondary),
        details: buildDetails("NETWORK", rawDetails || looksLikeTrace ? [] : [sanitizedMsg]),
      };
    }

    if (cancelled || /^cancelled$/i.test(rawCode) || /^abgebrochen$/i.test(sanitizedMsg)) {
      return {
        code: "CANCELLED",
        title: T.cancelled.title,
        sentence: T.cancelled.sentence,
        consequence: batch ? T.cancelled.batch : T.cancelled.game,
        nextSteps: steps(stepPrimary, stepSecondary),
        details: buildDetails("CANCELLED"),
      };
    }

    let fallbackMsg = T.fallback.sentence;
    if (!looksLikeTrace && sanitizedMsg && !/^unbekannter fehler$/i.test(sanitizedMsg)) {
      fallbackMsg = /[äöüß]|Wähle|Teilmenge|Diese Karte|Gib ein|im Deck|Sammlung|nicht erlaubt|Ungültig|Fehlgeschlagen/i.test(sanitizedMsg)
        ? sanitizedMsg
        : T.fallback.serverSentence(sanitizedMsg);
    }
    return {
      code: rawCode || "UNKNOWN",
      title: T.fallback.title,
      sentence: fallbackMsg,
      consequence: batch ? T.fallback.batch : T.fallback.game,
      nextSteps: steps({ action: "retry", label: T.action.retry, primary: true }, stepSecondary),
      details: buildDetails(rawCode || "UNKNOWN"),
    };
  }

  function renderErrorCard(spec, handlers = {}) {
    const info = spec && typeof spec === "object" && spec.sentence ? spec : classifyError(spec);
    const actions = [];
    for (const step of info.nextSteps || []) {
      const fn = handlers && typeof handlers[step.action] === "function" ? handlers[step.action] : null;
      if (!fn && step.action === "build") {
        actions.push(el("a", { class: `btn${step.primary ? " primary" : ""}`, href: "index.html" }, step.label));
      } else if (fn) {
        actions.push(el("button", { type: "button", class: step.primary ? "primary" : "", onclick: fn }, step.label));
      }
    }
    // The diagnostics are always one click away, never the headline: class, hash and raw
    // output live in the details — also for a spec a caller built by hand.
    const detailsText = info.details || (info.code ? `Code: ${info.code}` : texts().noDiagnostics);
    return el("div", { class: "error-card", role: "alert" },
      el("div", { class: "error-card-head" },
        el("span", { class: "pill bad" }, texts().errorPill),
        el("strong", { class: "error-card-title" }, info.title)),
      el("p", { class: "error-card-sentence" }, info.sentence),
      info.consequence ? el("p", { class: "error-card-consequence" }, info.consequence) : null,
      actions.length ? el("div", { class: "error-card-actions" }, actions) : null,
      el("details", { class: "error-details" },
        el("summary", {}, texts().techDetails),
        el("pre", { class: "error-out" }, detailsText)));
  }

  const busyControlLocks = new WeakMap();

  function setControlsBusy(targets, isBusy) {
    const raw = (Array.isArray(targets) ? targets : [targets]).flat(Infinity).filter(Boolean);
    const hasDoc = typeof document !== "undefined";
    const nodes = new Set();
    for (const target of raw) {
      const node = typeof target === "string" ? (hasDoc ? document.getElementById(target.replace(/^#/, "")) : null) : target;
      if (node && typeof node === "object") nodes.add(node);
    }
    for (const node of nodes) {
      if (isBusy) {
        const entry = busyControlLocks.get(node);
        if (entry) {
          entry.count += 1;
        } else {
          busyControlLocks.set(node, { count: 1, prevDisabled: Boolean(node.disabled) });
        }
        if ("disabled" in node) node.disabled = true;
        if (node.setAttribute) node.setAttribute("aria-busy", "true");
        if (node.classList && node.classList.add) node.classList.add("is-busy");
      } else {
        const entry = busyControlLocks.get(node);
        if (!entry) continue;
        entry.count -= 1;
        if (entry.count > 0) continue;
        busyControlLocks.delete(node);
        if ("disabled" in node) node.disabled = entry.prevDisabled;
        if (node.removeAttribute) node.removeAttribute("aria-busy");
        if (node.classList && node.classList.remove) node.classList.remove("is-busy");
      }
    }
  }

  function createBusyView(opts = {}) {
    const title = opts.title || texts().busyTitle;
    const stages = Array.isArray(opts.stages) ? opts.stages.filter((s) => s && s.text) : [];
    const compact = Boolean(opts.compact);
    const lines = Number.isInteger(opts.lines) ? opts.lines : (compact ? 1 : 3);
    const initialStage = (stages[0] && stages[0].text) || opts.subtitle || "";
    const timerBadge = el("span", { class: "busy-timer" }, texts().busyTimer(0));
    const stageEl = el("div", { class: "busy-stage" }, initialStage);
    const cardAttrs = {
      class: `busy-card${compact ? " compact" : ""}`,
      role: "status",
      "aria-live": "polite",
      "aria-busy": "true",
    };
    if (opts.id) cardAttrs.id = opts.id;
    const skel = lines > 0
      ? el("div", { class: "busy-skeleton" }, Array.from({ length: lines }, (_, i) =>
          el("div", { class: `skeleton${i === lines - 1 && lines > 1 ? " short" : ""}` })))
      : null;
    const node = el("div", cardAttrs,
      el("div", { class: "busy-head" },
        el("span", { class: "spinner", "aria-hidden": "true" }),
        el("strong", { class: "busy-title" }, title),
        timerBadge),
      stageEl,
      el("div", { class: "busy-bar", "aria-hidden": "true" }, el("div", { class: "busy-bar-fill" })),
      skel);

    let seconds = 0;
    let manualStage = false;
    let seenConnected = Boolean(node.isConnected);
    let detachedTicks = 0;
    let stopped = false;
    let timerId = null;
    const stop = () => {
      if (stopped) return;
      stopped = true;
      if (timerId !== null) {
        clearInterval(timerId);
        timerId = null;
      }
      if (node.removeAttribute) node.removeAttribute("aria-busy");
    };
    if (typeof setInterval === "function") {
      timerId = setInterval(() => {
        if (stopped) return;
        if (node.isConnected) {
          seenConnected = true;
          detachedTicks = 0;
        } else if (seenConnected || ++detachedTicks >= 1) {
          stop();
          return;
        }
        seconds += 1;
        timerBadge.textContent = texts().busyTimer(seconds);
        if (!manualStage && stages.length) {
          let active = stages[0];
          for (const st of stages) {
            if ((Number(st.afterSec) || 0) <= seconds) active = st;
          }
          if (active && active.text && stageEl.textContent !== active.text) {
            stageEl.textContent = active.text;
          }
        }
      }, 1000);
    }
    return {
      el: node,
      setStage(text) {
        manualStage = true;
        stageEl.textContent = String(text || "");
      },
      stop,
    };
  }

  // The combo data lists cards only; Spellbook's further conditions are free text (#2634).
  const comboNote = {
    en: "A combo can need more than its listed cards, for example another creature in play. Those conditions are only on Commander Spellbook.",
    de: "Eine Kombo kann mehr brauchen als die gelisteten Karten, zum Beispiel eine weitere Kreatur im Spiel. Solche Bedingungen stehen nur bei Commander Spellbook.",
  };

  // Localize repo-seeded deck revision notes in EN mode while preserving stored DB values.
  function displayDeckNote(note) {
    const text = note === null || note === undefined ? "" : String(note);
    if (!text || !pageIsEnglish()) return text;
    const match = /^Repo-Startdeck aus (.+)$/.exec(text);
    return match ? `Starter deck from ${match[1]}` : text;
  }

  return { comboNote, recall, remember, el, h: el, kids, toast, fail, germanError, englishError, displayDeckNote, classifyError, renderErrorCard, mapFailureReason, sanitizeTechnicalText, request, api: request, clearSharedCache, busy, loading, skeleton, createBusyView, setControlsBusy, num, pct, numFlex, numSig, simStatusLabel, limitNumber, workspacePageEnglish, workspaceEnglish, workspaceText, withWorkspacePresentation, sourceLayerLabel, dataLayerLabel, importCommandLabel, dataState, effectiveTheme, applyTheme };
})();

