"use strict";
// Commander Studio: the one app shell. Every page carries an empty <header id="brand" class="app-shell">
// and this script (loaded right after it) fills it, so the brand, the area links, the commander
// pick, the status chip and the theme toggle exist once and cannot drift between pages. ui.js adds the
// behaviour (current page, commander badge, theme, bridge and data state). No HTML strings: DOM only.

(() => {
  const SVG = "http://www.w3.org/2000/svg";
  // One string table per language, selected by the page’s <html lang>. Hrefs and ids never change.
  const GERMAN_TEXTS = {
    areas: ["Tisch", "Deckbau", "Tierliste", "Deck-Browser", "Spielen", "Simulieren", "Daten"],
    areasLabel: "Bereiche",
    statusTitle: "Bridge-, Qualifikations- und Datenstand",
    popLabel: "Status des Studios",
    bridgeHeading: "Bridge und Qualifikation",
    bridgeLoading: "Stand wird geladen …",
    dataHeading: "Datenlage",
    simHeading: "Simulationsergebnisse",
    simNote: "Messungen aus Simulationen sind SIMULATED_RESULT: sie zeigen, was Simulationspartien ergeben haben, sind keine Qualifikation und fließen nie in die Tierliste ein.",
    commanderChoose: "Commander wählen",
  };
  // ---- English texts (lang="en") ----
  const ENGLISH_TEXTS = {
    areas: ["Table", "Build", "Tier list", "Deck browser", "Play", "Simulate", "Data"],
    areasLabel: "Areas",
    statusTitle: "Bridge, qualification and data state",
    popLabel: "Studio status",
    bridgeHeading: "Bridge and qualification",
    bridgeLoading: "Loading state …",
    dataHeading: "Data coverage",
    simHeading: "Simulation results",
    simNote: "Measurements from simulations are SIMULATED_RESULT: they show what simulated games produced, are no qualification and never flow into the tier list.",
    commanderChoose: "Choose commander",
  };
  // ---- end English texts ----
  const T = document.documentElement && document.documentElement.lang === "en" ? ENGLISH_TEXTS : GERMAN_TEXTS;
  const AREA_HREFS = ["tisch.html", "index.html", "bewertungen.html", "decks.html", "spielen.html", "simulieren.html", "daten.html"];
  // One line icon per area, in the order of AREA_HREFS: a fanned hand, a curve of columns, ranked rows,
  // a pile of decks, two crossed blades, a field of games, a drum of data. They only repeat the label next to them.
  const AREA_ICONS = [
    "M8.5 4.5h7v12h-7zM8.5 7.5 4.6 8.9l3.3 9.2 2.6-.9M15.5 7.5l3.9 1.4-3.3 9.2-2.6-.9",
    "M4 20v-7h4v7M10 20V5h4v15M16 20v-10h4v10M3 20h18",
    "M4 6h16M4 12h11M4 18h6",
    "M7 4h12v13M5 7h11v13H5z",
    "M5 4l12 12M19 4 7 16M4.5 14.5l5 5M19.5 14.5l-5 5M7 17l-3 3M17 17l3 3",
    "M4 4h4v4H4zM10 4h4v4h-4zM16 4h4v4h-4zM4 10h4v4H4zM10 10h4v4h-4zM16 10h4v4h-4zM4 16h4v4H4zM10 16h4v4h-4z",
    "M5 6c0-1.3 3.1-2.5 7-2.5s7 1.2 7 2.5-3.1 2.5-7 2.5S5 7.3 5 6zM5 6v12c0 1.3 3.1 2.5 7 2.5s7-1.2 7-2.5V6M5 12c0 1.3 3.1 2.5 7 2.5s7-1.2 7-2.5",
  ];
  const AREAS = AREA_HREFS.map((href, index) => [href, T.areas[index]]);
  const script = document.currentScript;
  const shell = (script && script.previousElementSibling && script.previousElementSibling.id === "brand")
    ? script.previousElementSibling : document.getElementById("brand");
  if (!shell || shell.dataset.mounted) return;
  shell.dataset.mounted = "1";

  const make = (tag, attrs = {}, ...kids) => {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    node.append(...kids);
    return node;
  };
  const svg = (tag, attrs) => {
    const node = document.createElementNS(SVG, tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    return node;
  };

  // brand mark: a table seen from above (ring) with a four-pointed seat star in the middle
  const mark = svg("svg", { class: "brand-mark", viewBox: "0 0 32 32", "aria-hidden": "true", focusable: "false" });
  mark.append(
    svg("circle", { cx: "16", cy: "16", r: "13.5", fill: "none", stroke: "currentColor", "stroke-width": "2" }),
    svg("path", { d: "M16 7.5l2.6 5.9 5.9 2.6-5.9 2.6L16 24.5l-2.6-5.9L7.5 16l5.9-2.6z", fill: "currentColor" }),
  );
  const title = document.documentElement.lang === "de"
    ? shell.getAttribute("data-de-data-title") || shell.dataset.title || ""
    : shell.dataset.title || "";
  const logo = make("a", { class: "logo", href: "tisch.html" }, mark, make("span", { class: "brand-word" }, "Commander Studio"));
  const heading = make("h1", { class: "brand-h1" }, logo);
  if (title) heading.append(make("span", { class: "visually-hidden" }, ` – ${title}`));

  const nav = make("nav", { id: "areas", "aria-label": T.areasLabel });
  AREAS.forEach(([href, label], index) => {
    const icon = svg("svg", { class: "area-icon", viewBox: "0 0 24 24", "aria-hidden": "true", focusable: "false" });
    icon.append(svg("path", { d: AREA_ICONS[index], fill: "none", stroke: "currentColor", "stroke-width": "1.7", "stroke-linejoin": "round", "stroke-linecap": "round" }));
    nav.append(make("a", { href }, icon, make("span", {}, label)));
  });

  const chip = make("button", { id: "shell-status", class: "shell-status", type: "button", "aria-expanded": "false", "aria-controls": "shell-pop", "data-tone": "idle", title: T.statusTitle },
    make("span", { class: "shell-dot", "aria-hidden": "true" }),
    make("span", { class: "shell-status-text", id: "shell-status-text", "data-short": "Status" }, "Status"),
    make("span", { class: "shell-status-text shell-gap", id: "shell-gap", hidden: "" }));
  const pop = make("div", { id: "shell-pop", class: "shell-pop", role: "region", "aria-label": T.popLabel, hidden: "" },
    make("section", { id: "shell-pop-bridge" }, make("h2", {}, T.bridgeHeading), make("p", { id: "shell-pop-bridge-text" }, T.bridgeLoading)),
    make("section", { id: "shell-pop-data", hidden: "" }, make("h2", {}, T.dataHeading)),
    make("section", { id: "shell-pop-sim" }, make("h2", {}, T.simHeading),
      make("p", {}, T.simNote)));
  const statusWrap = make("span", { class: "shell-status-wrap" }, chip, pop);

  shell.append(heading, nav, make("span", { class: "spacer" }));
  shell.append(statusWrap);
  if (shell.dataset.select !== "none") {
    shell.append(make("label", {}, "Commander ", make("select", { id: "commander-select", "aria-label": T.commanderChoose })));
  }
  if (typeof StudioLocale !== "undefined") {
    const languageLabel = StudioLocale.text("Language", "Sprache");
    const language = make("select", { id: "studio-language", "aria-label": languageLabel, title: languageLabel },
      make("option", { value: "en", lang: "en" }, "English"),
      make("option", { value: "de", lang: "de" }, "Deutsch"));
    language.value = StudioLocale.language;
    language.addEventListener("change", () => {
      const problem = StudioLocale.selectLanguage(language.value);
      if (problem) {
        language.value = StudioLocale.language;
        StudioUI.fail(problem);
      }
    });
    shell.append(language);
  }
  shell.append(make("button", { id: "theme-toggle", type: "button", class: "ghost" }));
})();
