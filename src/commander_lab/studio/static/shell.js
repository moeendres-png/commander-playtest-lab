"use strict";
// Commander Studio: the one app shell. Every page carries an empty <header id="brand" class="app-shell">
// and this script (loaded right after it) fills it, so the brand, the five area links, the commander
// pick, the status chip and the theme toggle exist once and cannot drift between pages. ui.js adds the
// behaviour (current page, commander badge, theme, bridge and data state). No HTML strings: DOM only.

(() => {
  const SVG = "http://www.w3.org/2000/svg";
  const AREAS = [
    ["index.html", "Deckbau"],
    ["tierliste.html", "Tierliste"],
    ["decks.html", "Deck-Browser"],
    ["partie.html", "Partien"],
    ["daten.html", "Daten"],
  ];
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
  const title = shell.dataset.title || "";
  const logo = make("a", { class: "logo", href: "index.html" }, mark, make("span", { class: "brand-word" }, "Commander Studio"));
  const heading = make("h1", { class: "brand-h1" }, logo);
  if (title) heading.append(make("span", { class: "visually-hidden" }, ` – ${title}`));

  const nav = make("nav", { id: "areas", "aria-label": "Bereiche" });
  for (const [href, label] of AREAS) nav.append(make("a", { href }, label));

  const chip = make("button", { id: "shell-status", class: "shell-status", type: "button", "aria-expanded": "false", "aria-controls": "shell-pop", "data-tone": "idle", title: "Bridge-, Qualifikations- und Datenstand" },
    make("span", { class: "shell-dot", "aria-hidden": "true" }),
    make("span", { class: "shell-status-text", id: "shell-status-text" }, "Status"),
    make("span", { class: "shell-status-text shell-gap", id: "shell-gap", hidden: "" }));
  const pop = make("div", { id: "shell-pop", class: "shell-pop", role: "region", "aria-label": "Status des Studios", hidden: "" },
    make("section", { id: "shell-pop-bridge" }, make("h2", {}, "Bridge und Qualifikation"), make("p", { id: "shell-pop-bridge-text" }, "Stand wird geladen …")),
    make("section", { id: "shell-pop-data", hidden: "" }, make("h2", {}, "Datenlage")),
    make("section", { id: "shell-pop-sim" }, make("h2", {}, "Simulationsergebnisse"),
      make("p", {}, "Messungen aus Simulationen sind SIMULATED_RESULT: sie zeigen, was Simulationspartien ergeben haben, sind keine Qualifikation und fließen nie in die Tierliste ein.")));
  const statusWrap = make("span", { class: "shell-status-wrap" }, chip, pop);

  shell.append(heading, nav, make("span", { class: "spacer" }));
  shell.append(statusWrap);
  if (shell.dataset.select !== "none") {
    shell.append(make("label", {}, "Commander ", make("select", { id: "commander-select", "aria-label": "Commander wählen" })));
  }
  shell.append(make("button", { id: "theme-toggle", type: "button", class: "ghost" }));
})();
