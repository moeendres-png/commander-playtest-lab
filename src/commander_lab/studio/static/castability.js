"use strict";

const castabilityGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Colour castability (#1415, #1404 option 2): exact, conditioned on land drops (Karsten).
// Every probability names its condition; no land count advice. Rendered from renderNumbers.
// WP-2/WP-3 (#1404): sources "direkt" and "über Suchland" (calculation assumption shown on the
// page), the commander on curve and the exact land count table 30-40.
// The opening-hand figure is shown through the number contract (zahl.js, #1659) as EXAKT.
// WP-4 (#1404): tapped classes per land from the rules text with the quoted sentence (n of N,
// "unbekannt" is its own class) and the colour access of stage 2 (exact, lower/upper bound,
// one assumption shown on the page).


const CAST_ROLE_ASSUMPTION = (castabilityGerman ? "Sieben Karten ohne Mulligan, dann eine, zwei und drei weitere in Zug 1–3. Mehrspieler (Free-for-all): jeder zieht in Zug 1. Nur der Startspieler im 2-Spieler-Spiel zieht in Zug 1 nicht und sieht je eine Karte weniger; keine Spaltenverschiebung. Nenner ist das Deck ohne Commander. Eine Karte zählt für jede ihrer Rollen, aber Rollen werden nicht addiert. Fehlende Rollen sind unbekannt und nicht rollenlos; die Werte sind daher Untergrenzen. Die Vorderseite bestimmt, ob eine Karte als Land zählt. Eine Land-Rückseite zählt als Nichtland; das ändert die Wahrscheinlichkeiten nicht." : "Seven cards without a mulligan, then one, two, and three more on turns 1–3. In multiplayer free-for-all every player draws on turn 1. Only the starting player of a two-player game skips the turn 1 draw and sees one fewer card; do not read another column. The deck excluding the commander supplies the denominator. A card counts toward each of its roles, but roles are never added. Missing role data means unknown, not no role, so these are lower bounds. The front face determines land status; a card with a land on the back counts as nonland. That distinction does not change the probabilities.");
const CAST_LAND_ORIGIN = (castabilityGerman ? "aus Kartendaten (erzeugtes Mana und Typzeile) und Regeltext der Vorderseite ohne Erinnerungstext, nie aus Kartennamen" : "from card data (produced mana and type line) and front-face rules text without reminder text, never from card names");
const CAST_FETCH_ASSUMPTION = (castabilityGerman ? "Rechenannahme, keine Regelaussage: Ein Suchland zählt für jede Farbe, die ein passendes Land im Deck erzeugt (nach Standard-Supertyp und Standardlandtypen, nie nach dem Namen). Im gemeinsamen Ereignis zählt es wie ein mehrfarbiges Land als ein Land. Es wird angenommen, dass ein passendes Land in der Bibliothek liegt. Getappter Eintritt, Lebens- oder Aktivierungskosten und Suchländer für zwei Länder bleiben unberücksichtigt. Ramp-Zauber sind ausgeschlossen." : "Calculation assumption, not a rules ruling: a fetch land counts as a source of each color produced by a matching land in the deck, based on the basic supertype and basic land types, never the name. It counts as one land for the joint event, like a multicolor land. A matching land is assumed to remain in the library. This does not account for tapped entry, life or activation costs, or fetch lands that find two lands. Ramp spells are excluded.");
const CAST_TAPPED_ORIGIN = (castabilityGerman ? "Regeltext der Vorderseite ohne Erinnerungstext, Satz für Satz und nur wenn das Land selbst gemeint ist („this land“, „it“ oder sein Name). Der Name allein und Spielannahmen werden nicht verwendet." : "Front-face rules text without reminder text, sentence by sentence, and only when the land itself is the subject (“this land,” “it,” or its name). The name alone and play assumptions are not used.");
const CAST_TAPPED_RULE = (castabilityGerman ? "Immer getappt: Der Regeltext verlangt getappten Eintritt ohne Bedingung. Bedingt getappt: Der Eintritt hängt von einer Bedingung oder Wahl ab. Ungetappt: Kein Text über getappten Eintritt. Unbekannt: Regeltext fehlt oder formuliert den Eintritt anders. Suchländer werden nach ihrem eigenen Eintritt eingeordnet; bringen sie ein Land getappt ins Spiel, wird das separat zitiert." : "Always tapped: the rules text says the land enters tapped unconditionally. Conditionally tapped: entry depends on a condition or choice. Untapped: no text about entering tapped. Unknown: rules text missing or tapped entry phrased differently. Fetch lands are classified by their own entry; if they bring in a land tapped, that is quoted separately.");
const CAST_ACCESS_ASSUMPTION = (castabilityGerman ? "Annahme: Ein bis Zug T gezogenes, ungetappt eintretendes Land der Farbe wird bis Zug T gespielt." : "Assumption: a land of the color drawn by turn T that enters untapped is played by turn T.");
const CAST_ACCESS_RULE = (castabilityGerman ? "Es zählen nur direkte Quellen, keine Suchländer und keine früher getappt gespielten Länder. Die Untergrenze zählt bedingt getappte und nicht eingeordnete Länder als getappt. Die Obergrenze zählt sie als ungetappt und Länder unbekannter Farbe für jede Farbe. Die exakte hypergeometrische Rechnung ohne Mulligans oder Extrazüge verwendet für Mehrspieler (Free-for-all, jeder zieht in Zug 1) 7 + T Karten bis Zug T. Nur der Startspieler im 2-Spieler-Spiel sieht 6 + T Karten; die Schwelle bleibt T, keine Spaltenverschiebung. Starthand: mindestens eine direkte Farbquelle unter sieben Karten, unabhängig von der Eintrittsklasse." : "Only direct sources count; no fetch lands or lands that entered tapped on earlier turns. The lower bound treats conditional and unclassified lands as tapped. The upper bound treats them as untapped and counts lands with unknown colors as sources for every color. Exact hypergeometric calculations without mulligans or extra draws use 7 + T cards by turn T in multiplayer free-for-all, where every player draws on turn 1. Only the starting player of a two-player game sees 6 + T cards; the threshold stays T, do not read another column. Opening hand: at least one direct source of the color among seven cards, regardless of entry class.");
const CAST_METHOD = (castabilityGerman ? "Exakte multivariate hypergeometrische Rechnung (Karsten 2022). Die Farbwahrscheinlichkeit setzt die nötigen Landdrops bis zum Manawert-Zug voraus. Die Landdrop-Wahrscheinlichkeit steht getrennt; mehrere Symbole oder Farben werden gemeinsam gerechnet. Jedes farbige Symbol braucht ein eigenes Land, ein Doppelland bezahlt ein Symbol. Mehrspieler (Free-for-all): jeder zieht in Zug 1 und sieht 7 + Zug Karten. Nur der Startspieler im 2-Spieler-Spiel sieht 6 + Zug Karten; die Schwelle bleibt der Zug. Keine Mulligans oder Extrazüge. Es zählen nur Länder; Suchländer nur unter der genannten Annahme." : "Exact multivariate hypergeometric calculation (Karsten 2022). Color probability is conditional on making land drops through the mana-value turn. Land-drop probability is separate, and multiple symbols or colors are evaluated jointly. Each colored symbol needs its own land; a dual land pays for one symbol. In multiplayer free-for-all every player draws on turn 1 and sees 7 + turn cards. Only the starting player of a two-player game sees 6 + turn cards; the threshold stays the turn number. No mulligans or extra draws. Only lands count as sources; fetch lands are included only under the stated assumption.");
const CAST_REASONS = {
  "Manawert unbekannt": "mana value unknown",
  "kein Regeltext in den Kartendaten": "no rules text in card data",
  "Suche hängt an einem Ziel (Fähigkeit mit „target“)": "search depends on a target",
  "Suchtext ist keine Suche nach Standardland oder Standardland-Typ": "the search does not specify a basic land or basic land type",
  "keine Kartendaten zum erzeugten Mana": "no card data for produced mana",
  "Satz zum getappten Eintritt hat keine lesbare Form": "the tapped-entry sentence cannot be classified",
};

function castReasonText(reason) { return castabilityGerman || !Object.hasOwn(CAST_REASONS, reason) ? reason : CAST_REASONS[reason]; }

function castHandRuleText(rule) {
  return !castabilityGerman && typeof rule === "string" ? rule.replace(/^(\d+) bis (\d+) Länder und mindestens eine Nicht-Land-Karte mit Manawert höchstens (\d+)$/, "$1–$2 lands and at least one nonland card with mana value $3 or less") : rule;
}

function castConditionText(condition) {
  return !castabilityGerman && typeof condition === "string" ? condition.replace(/^bedingt auf mindestens (\d+) Länder unter (\d+) gezogenen Karten$/, "Conditional on at least $1 lands among $2 cards drawn") : condition;
}

function castSearchFor(search) {
  if (castabilityGerman) return String(search);
  return String(search).replaceAll("Land mit Standardland-Typ", "land with a basic land type")
    .replaceAll("Standardland", "basic land").replaceAll("Standard-", "basic ")
    .replaceAll(" oder ", " or ").replaceAll(" und ", " and ");
}

function castPct(value) { return value === null || value === undefined ? (castabilityGerman ? "unbekannt" : "unknown") : StudioUI.pct(value, 1); }

// Starting-hand chance per role (#1404): P(>= 1 card of the role) in 7 cards and after 1-3 more.
function handRoleNodes(h, hr, roleName) {
  const head = [(castabilityGerman ? "Start" : "Opening"), (castabilityGerman ? "Zug 1" : "Turn 1"), (castabilityGerman ? "Zug 2" : "Turn 2"), (castabilityGerman ? "Zug 3" : "Turn 3")];
  const out = [h("h3", {}, (castabilityGerman ? "Rollen in der Starthand" : "Roles in the opening hand")),
    h("p", { class: "note" }, `Role data available for ${StudioUI.num(hr.cards_with_role_data)} of ${StudioUI.num(hr.library)} deck cards (nonland: ${StudioUI.num(hr.nonland_with_role_data)} of ${StudioUI.num(hr.nonland_cards)}${hr.modal_land_cards ? (castabilityGerman ? `, davon ${StudioUI.num(hr.modal_land_cards)} Modal-Land-Karten mit Land-Rückseite` : `, including ${StudioUI.num(hr.modal_land_cards)} modal cards with a land on the back`) : ""}). ${CAST_ROLE_ASSUMPTION}`)];
  if (!hr.roles_known) return [...out, h("p", { id: "hand-roles", class: "warn" }, (castabilityGerman ? "Für diese Karten sind keine Rollen bekannt: keine Wahrscheinlichkeit berechnet (unbekannt, nicht 0)." : "No known roles for these cards. Probability not calculated (unknown, not zero)."))];
  const sorted = [...hr.roles].sort((a, b) => roleName(a.role).localeCompare(roleName(b.role), "de"));
  const rows = sorted.flatMap((item) => [
    h("tr", { class: "facts-row" },
      h("td", {}, h("div", {}, roleName(item.role)), h("div", { class: "note" }, (castabilityGerman ? `Karten im Deck: ${StudioUI.num(item.cards)} von ${StudioUI.num(item.of)}` : `Cards in the deck: ${StudioUI.num(item.cards)} of ${StudioUI.num(item.of)}`))),
      ...item.hands.map((hand) => h("td", { class: "num", title: (castabilityGerman ? `${StudioUI.num(hand.draws)} Karten: mindestens eine Karte der Rolle` : `${StudioUI.num(hand.draws)} cards: at least one card with this role`) }, StudioUI.pct(hand.p_at_least_1, 1)))),
    h("tr", { class: "facts-basis" },
      h("td", { class: "note" }, (castabilityGerman ? "keine Karte" : "no card")),
      ...item.hands.map((hand) => h("td", { class: "num muted", title: (castabilityGerman ? `${StudioUI.num(hand.draws)} Karten: keine Karte der Rolle` : `${StudioUI.num(hand.draws)} cards: no card with this role`) }, StudioUI.pct(hand.p_none, 1)))),
  ]);
  return [...out,
    h("div", { class: "table-wrap" }, h("table", { id: "hand-roles" },
      h("thead", {}, h("tr", {}, h("th", {}, (castabilityGerman ? "Rolle" : "Role")),
        ...head.map((text) => h("th", { class: "num", title: (castabilityGerman ? "Start 7 Karten, Zug 1 8, Zug 2 9, Zug 3 10 (Ziehen in Zug 1)" : "7 cards at the start, 8 on turn 1, 9 on turn 2, 10 on turn 3 (draw on turn 1)") }, text)))),
      h("tbody", {}, rows))),
    h("p", { class: "note" }, (castabilityGerman ? "Karten in der Hand: Start 7, nach Zug 1 8, Zug 2 9, Zug 3 10. Je Rolle: obere Zeile mindestens eine Karte der Rolle, untere Zeile keine Karte der Rolle (zusammen 100 %, durch Rundung bis 0,1 Prozentpunkt Abweichung). Rollen sind öffentliche Marken (Tagger); eine Karte zählt für jede ihrer Rollen." : "Cards seen: 7 at the start, 8 after turn 1, 9 after turn 2, and 10 after turn 3. For each role, the top row is the chance of at least one card with that role; the bottom row is the chance of none. Together they sum to 100%, allowing for up to 0.1 percentage points of rounding. Roles are public Tagger labels; each card counts toward all of its roles."))];
}

// Sources per colour as "U 17" (direct) or "U 20 (+3)" (with search lands).
function castSources(sources, direct) {
  return Object.entries(sources || {}).map(([colour, count]) => {
    const plus = direct && direct[colour] !== undefined && count > direct[colour] ? ` (+${StudioUI.num(count - direct[colour], 0)})` : "";
    return `${colour} ${StudioUI.num(count, 0)}${plus}`;
  }).join(" · ") || "–";
}

// WP-2: land classes from card data and rules text, with n/N and the calculation assumption.
function landClassNodes(h, classes) {
  if (!classes) return [];
  const c = classes.counts || {};
  const out = [h("p", { id: "land-classes", class: "note" },
    (castabilityGerman ? `Landklassen (${CAST_LAND_ORIGIN}): direkt ${StudioUI.num(c.direkt || 0, 0)}, Suchländer ${StudioUI.num(c.suchland || 0, 0)}, kein farbiges Mana ${StudioUI.num(c.ohne_farbe || 0, 0)}, unbekannt ${StudioUI.num(c.unbekannt || 0, 0)}. Klasse bestimmt für ${StudioUI.num(classes.classified, 0)} von ${StudioUI.num(classes.of, 0)} Ländern.` : `Land classes (${CAST_LAND_ORIGIN}): direct ${StudioUI.num(c.direkt || 0, 0)}, fetch lands ${StudioUI.num(c.suchland || 0, 0)}, no colored mana ${StudioUI.num(c.ohne_farbe || 0, 0)}, unknown ${StudioUI.num(c.unbekannt || 0, 0)}. Class identified for ${StudioUI.num(classes.classified, 0)} of ${StudioUI.num(classes.of, 0)} lands.`))];
  const search = classes.search_lands || [];
  if (search.length) {
    out.push(h("ul", { id: "search-lands", class: "note" }, search.map((land) => h("li", {},
      `${land.name}${land.quantity > 1 ? ` (${StudioUI.num(land.quantity, 0)}×)` : ""}: searches for ${castSearchFor(land.searches_for)}; `,
      land.reach.length ? (castabilityGerman ? `passende Länder im Deck: ${StudioUI.num(land.targets, 0)}, erreichbare Farben ${land.reach.join("")}` : `matching lands in the deck: ${StudioUI.num(land.targets, 0)}, colors available: ${land.reach.join("")}`) : (castabilityGerman ? `kein passendes Land im Deck (${StudioUI.num(land.targets || 0, 0)}): Quelle keiner Farbe (bekannt, nicht unbekannt)` : `no matching land in the deck (${StudioUI.num(land.targets || 0, 0)}): no available color (known, not unknown)`)))));
  }
  const unknown = classes.unknown || [];
  if (unknown.length) {
    out.push(h("p", { id: "land-classes-unknown", class: "warn" }, (castabilityGerman ? `Unbekannt (weder direkt noch als Suchland gezählt, nicht null): ${unknown.map((land) => `${land.name} – ${castReasonText(land.reason)}`).join("; ")}.` : `Unknown (excluded from direct and fetch-land counts, not counted as zero): ${unknown.map((land) => `${land.name} – ${castReasonText(land.reason)}`).join("; ")}.`)));
  }
  out.push(h("p", { id: "search-assumption", class: "note" }, h("strong", {}, (castabilityGerman ? "Annahme: " : "Assumption: ")), CAST_FETCH_ASSUMPTION));
  return out;
}

// The stage-2 event is "an untapped direct source", not the colour access: said at the table (#1755 review).
const ACCESS_NOTE = (castabilityGerman ? "Keine Grenze des Farbzugriffs: getappte Länder aus Zug 1, die in Zug 2 schon Mana geben, sind nicht gezählt. „Exakt“ gilt nur für das genannte Ereignis (ungetappte direkte Quelle); die zwei Werte sind Grenzen nur wegen bedingt getappter und unbekannter Länder." : "These figures are not bounds on overall color access: lands that enter tapped on turn 1 and produce mana on turn 2 are not counted. “Exact” applies only to the stated event (an untapped direct source). The two values are bounds due only to conditional and unclassified tapped lands.");
const TAP_LABELS = { immer_getappt: (castabilityGerman ? "immer getappt" : "always tapped"), bedingt_getappt: (castabilityGerman ? "bedingt getappt" : "conditionally tapped"), ungetappt: "untapped", unbekannt: (castabilityGerman ? "unbekannt" : "unknown") };

// A lower and an upper bound as one value when they agree, else "a – b".
function castRange(low, high) {
  if (low === null || low === undefined || high === null || high === undefined) return (castabilityGerman ? "unbekannt" : "unknown");
  return low === high ? castPct(low) : `${castPct(low)} – ${castPct(high)}`;
}

// WP-4 stage 1 and 2: tapped classes (n of N, quoted rules text) and the colour access.
function tappedNodes(h, tapped, access) {
  if (!tapped) return [];
  const c = tapped.counts || {};
  const out = [h("h3", {}, (castabilityGerman ? "Getappte Länder (Tempo)" : "Lands entering tapped (tempo)")),
    h("p", { id: "tapped-classes" }, (castabilityGerman ? `Von ${StudioUI.num(tapped.of, 0)} Ländern: immer getappt ${StudioUI.num(c.immer_getappt || 0, 0)} von ${StudioUI.num(tapped.of, 0)}, bedingt getappt ${StudioUI.num(c.bedingt_getappt || 0, 0)} von ${StudioUI.num(tapped.of, 0)}, ungetappt ${StudioUI.num(c.ungetappt || 0, 0)} von ${StudioUI.num(tapped.of, 0)}, unbekannt ${StudioUI.num(c.unbekannt || 0, 0)} von ${StudioUI.num(tapped.of, 0)} – Klasse bestimmt für ${StudioUI.num(tapped.classified, 0)} von ${StudioUI.num(tapped.of, 0)} Ländern.` : `Of ${StudioUI.num(tapped.of, 0)} lands: always tapped ${StudioUI.num(c.immer_getappt || 0, 0)} of ${StudioUI.num(tapped.of, 0)}, conditionally tapped ${StudioUI.num(c.bedingt_getappt || 0, 0)} of ${StudioUI.num(tapped.of, 0)}, untapped ${StudioUI.num(c.ungetappt || 0, 0)} of ${StudioUI.num(tapped.of, 0)}, unknown ${StudioUI.num(c.unbekannt || 0, 0)} of ${StudioUI.num(tapped.of, 0)}. Class identified for ${StudioUI.num(tapped.classified, 0)} of ${StudioUI.num(tapped.of, 0)} lands.`)),
    h("p", { class: "note" }, (castabilityGerman ? `Quelle: ${CAST_TAPPED_ORIGIN} Regel: ${CAST_TAPPED_RULE}` : `Source: ${CAST_TAPPED_ORIGIN} Rule: ${CAST_TAPPED_RULE}`))];
  const quoted = (tapped.lands || []).filter((land) => land.class !== "ungetappt" || land.fetch_quote);
  if (quoted.length) {
    out.push(h("div", { class: "table-wrap" }, h("table", { id: "tapped-lands" },
      h("thead", {}, h("tr", {}, h("th", {}, "Land"), h("th", {}, (castabilityGerman ? "Klasse" : "Class")), h("th", {}, (castabilityGerman ? "Regeltext (Zitat)" : "Rules text (quote)")))),
      h("tbody", {}, quoted.map((land) => h("tr", { class: land.class === "unbekannt" ? "warn" : "" },
        h("td", {}, land.name, land.quantity > 1 ? ` (${StudioUI.num(land.quantity, 0)}×)` : ""),
        h("td", {}, TAP_LABELS[land.class] || land.class),
        h("td", { class: "note" }, land.quote ? `„${land.quote}“` : (land.class === "unbekannt" ? castReasonText(land.reason) : (castabilityGerman ? "kein Satz zum getappten Eintritt" : "no text about entering tapped")),
          land.fetch_quote ? h("div", {}, (castabilityGerman ? `Geholtes Land: „${land.fetch_quote}“` : `Fetched land: “${land.fetch_quote}”`)) : "")))))));
  }
  if (!access || !access.colours || !access.colours.length) return out;
  out.push(h("h3", {}, (castabilityGerman ? "Ungetappte Quelle früh" : "Early untapped sources")),
    h("p", { id: "access-note", class: "note warn" }, ACCESS_NOTE),
    h("div", { class: "table-wrap" }, h("table", { id: "colour-access" },
      h("thead", {}, h("tr", {}, h("th", {}, (castabilityGerman ? "Farbe" : "Color")),
        h("th", { class: "num", title: (castabilityGerman ? "mindestens eine direkte Quelle der Farbe, gleich welcher Klasse, unter 7 Karten" : "At least one direct source of this color among 7 cards, regardless of entry class") }, (castabilityGerman ? "Starthand (7 Karten)" : "Opening hand (7 cards)")),
        ...[1, 2].map((turn) => h("th", { class: "num", title: (castabilityGerman ? `mindestens ein ungetapptes Land mit eigener Farbe unter ${StudioUI.num(7 + turn, 0)} Karten (nur direkte Quellen)` : `At least one untapped land that produces the color among ${StudioUI.num(7 + turn, 0)} cards (direct sources only)`) }, (castabilityGerman ? `ungetappte Quelle direkt Zug ${StudioUI.num(turn, 0)} (${StudioUI.num(7 + turn, 0)} Karten)` : `Direct untapped source by turn ${StudioUI.num(turn, 0)} (${StudioUI.num(7 + turn, 0)} cards)`))),
        h("th", { class: "num" }, (castabilityGerman ? "Quellen direkt (davon ungetappt)" : "Direct sources (untapped among them)")))),
      h("tbody", {}, access.colours.map((item) => h("tr", {},
        h("td", {}, h("span", { class: "ms ms-" + item.colour }, item.colour)),
        h("td", { class: "num" }, castRange(item.opening_hand.p, item.opening_hand.p_high)),
        ...item.turns.map((turn) => h("td", { class: "num" }, castRange(turn.p_low, turn.p_high))),
        h("td", { class: "num" }, `${StudioUI.num(item.sources, 0)} (${item.untapped_low === item.untapped_high ? StudioUI.num(item.untapped_low, 0) : `${StudioUI.num(item.untapped_low, 0)} – ${StudioUI.num(item.untapped_high, 0)}`})`)))))),
    h("p", { id: "access-assumption", class: "note" }, h("strong", {}, CAST_ACCESS_ASSUMPTION), " ", CAST_ACCESS_RULE,
      access.lands_unknown_colours ? (castabilityGerman ? ` ${StudioUI.num(access.lands_unknown_colours, 0)} Länder ohne Farbdaten: nur in der oberen Grenze.` : ` ${StudioUI.num(access.lands_unknown_colours, 0)} lands without color data: included only in the upper bound.`) : ""));
  return out;
}

// WP-3: the commander's own cost on curve from the command zone.
function commanderNodes(h, commanders) {
  if (!commanders || !commanders.length) return [];
  const rows = commanders.map((cmd) => {
    if (!cmd.known) return h("tr", {}, h("td", {}, cmd.name), h("td", { colspan: 5, class: "note" }, (castabilityGerman ? `unbekannt (${castReasonText(cmd.reason)})` : `unknown (${castReasonText(cmd.reason)})`)));
    const ws = cmd.with_search || {};
    return h("tr", { class: "facts-row" },
      h("td", { class: "nowrap" }, cmd.name, h("div", { class: "note" }, (castabilityGerman ? `${cmd.mana_cost || "ohne Kosten"} · Zug ${StudioUI.num(cmd.turn, 0)}${cmd.hybrid_or_phyrexian ? " · Hybrid/Phyrexia nicht eingerechnet" : ""}` : `${cmd.mana_cost || "no cost"} · Turn ${StudioUI.num(cmd.turn, 0)}${cmd.hybrid_or_phyrexian ? " · hybrid and Phyrexian symbols excluded" : ""}`))),
      h("td", { class: "num", title: (castabilityGerman ? "Land-Drops und Farben zusammen, direkt" : "Land drops and colors together, direct sources") }, castPct(cmd.p_on_curve)),
      h("td", { class: "num", title: (castabilityGerman ? "Land-Drops und Farben zusammen, mit Suchland" : "Land drops and colors together, including fetch lands") }, castPct(ws.p_on_curve)),
      h("td", { class: "num", title: (castabilityGerman ? `mindestens ${StudioUI.num(cmd.turn, 0)} Länder unter ${StudioUI.num(cmd.draws, 0)} Karten` : `at least ${StudioUI.num(cmd.turn, 0)} lands among ${StudioUI.num(cmd.draws, 0)} cards`) }, castPct(cmd.p_land_drops)),
      h("td", { class: "num", title: castConditionText(cmd.condition) }, castPct(cmd.p_colours_given_lands)),
      h("td", { class: "num", title: castConditionText(cmd.condition) }, castPct(ws.p_colours_given_lands)));
  });
  return [
    h("h3", {}, (castabilityGerman ? "Commander auf Kurve" : "Commander on curve")),
    h("div", { class: "table-wrap" }, h("table", { id: "commander-curve" },
      h("thead", {}, h("tr", {}, h("th", {}, "Commander"),
        h("th", { class: "num" }, (castabilityGerman ? "auf Kurve direkt" : "On curve (direct)")), h("th", { class: "num" }, (castabilityGerman ? "auf Kurve mit Suchland" : "On curve (with fetch lands)")),
        h("th", { class: "num" }, (castabilityGerman ? "Land-Drops" : "Land drops")), h("th", { class: "num" }, (castabilityGerman ? "Farben direkt*" : "Direct colors*")), h("th", { class: "num" }, (castabilityGerman ? "Farben mit Suchland*" : "Colors with fetch lands*")))),
      h("tbody", {}, rows))),
    h("p", { class: "note" }, (castabilityGerman ? "Commander aus der Kommandozone im Zug seines Manawerts: Bibliothek = Deck ohne Commander, erster Wurf ohne Commander-Steuer. „Auf Kurve“ = Land-Drops und Farben zusammen (Land-Drops × Farben). Jedes Farbsymbol braucht ein eigenes Land." : "Commander from the command zone on the turn equal to its mana value. The library excludes the commander, and the first cast has no commander tax. “On curve” means both land drops and colors (land drops × colors). Each colored symbol requires its own land.")),
    h("p", { id: "commander-start-note", class: "note" }, commanders.filter((cmd) => cmd.known).map((cmd) => (castabilityGerman ? `Mehrspieler (Free-for-all): jeder zieht in Zug 1; in Zug ${StudioUI.num(cmd.turn, 0)} ${StudioUI.num(cmd.draws, 0)} Karten. Nur der Startspieler im 2-Spieler-Spiel sieht in Zug ${StudioUI.num(cmd.turn, 0)} nur ${StudioUI.num(cmd.draws - 1, 0)} Karten; die Schwelle bleibt ${StudioUI.num(cmd.turn, 0)} Länder.` : `Multiplayer free-for-all: every player draws on turn 1; on turn ${StudioUI.num(cmd.turn, 0)} ${StudioUI.num(cmd.draws, 0)} cards. Only the starting player of a two-player game sees ${StudioUI.num(cmd.draws - 1, 0)} cards on turn ${StudioUI.num(cmd.turn, 0)}; the threshold stays ${StudioUI.num(cmd.turn, 0)} lands.`)).join(" ")),
  ];
}

// WP-3: exact land count table 30-40 (and the deck's own count), no advice.
function landCountNodes(h, table) {
  if (!table || !table.rows || !table.rows.length) return [];
  return [
    h("h3", {}, (castabilityGerman ? "Landzahl-Tabelle (30–40 Länder, exakt)" : "Land-count table (30–40 lands, exact)")),
    h("div", { class: "table-wrap" }, h("table", { id: "land-count-table" },
      h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", { class: "num", colspan: table.rows[0].cells.length, id: "land-count-player" }, (castabilityGerman ? "Mehrspieler (Free-for-all): jeder zieht in Zug 1 · 7 + Zug Karten" : "Multiplayer free-for-all: every player draws on turn 1 · 7 + turn cards"))),
        h("tr", {}, h("th", { class: "num" }, (castabilityGerman ? "Länder" : "Lands")),
        ...table.rows[0].cells.map((cell) => h("th", { class: "num", title: (castabilityGerman ? `mindestens ${StudioUI.num(cell.turn, 0)} Länder unter ${StudioUI.num(cell.draws, 0)} Karten` : `at least ${StudioUI.num(cell.turn, 0)} lands among ${StudioUI.num(cell.draws, 0)} cards`) }, (castabilityGerman ? `Zug ${StudioUI.num(cell.turn, 0)} · ${StudioUI.num(cell.draws, 0)} Karten` : `Turn ${StudioUI.num(cell.turn, 0)} · ${StudioUI.num(cell.draws, 0)} cards`))))),
      h("tbody", {}, table.rows.map((row) => h("tr", { class: row.deck ? "facts-row land-count-deck" : "" },
        h("td", { class: "num" }, StudioUI.num(row.lands, 0), row.deck ? " (Deck)" : ""),
        ...row.cells.map((cell) => h("td", { class: "num" }, castPct(cell.p)))))))),
    h("p", { class: "note" }, castabilityGerman ? `Jede Zeile nennt den Anteil der Ziehungen mit mindestens so vielen Ländern wie die Zugnummer. Die Bibliothek mit ${StudioUI.num(table.library, 0)} Karten lässt den Commander aus. Keine Mulligans, kein Extraziehen. Exakte hypergeometrische Werte, keine Empfehlung einer Landzahl. Gleiche Zählung wie „Farben auf Kurve“ (Mehrspieler/Free-for-all: jeder zieht in Zug 1, 7 + Zug Karten). Nur der Startspieler im 2-Spieler-Spiel sieht 6 + Zug Karten bei gleicher Schwelle; keine Spaltenverschiebung.` : `Each row gives the share of draws with at least as many lands as the turn number. The ${StudioUI.num(table.library, 0)}-card library excludes the commander. No mulligans or extra draws. Exact hypergeometric values, not a recommendation for land count. This uses the same counting as “On-curve colors” (multiplayer free-for-all: every player draws on turn 1, 7 + turn cards). Only the starting player of a two-player game sees 6 + turn cards at the same threshold; do not read another column.`),
  ];
}

function castabilityNodes(h, data, open, roleName) {
  const pipLabel = (label) => h("span", {}, ...label.split("").map((letter) => h("span", { class: "ms ms-" + letter }, letter)));
  const names = (cards) => h("span", {}, ...cards.flatMap((card, index) => [index ? ", " : "",
    h("a", { href: "#", class: "nm", onclick: (event) => { event.preventDefault(); open(card.card_id); } }, card.name)]));
  const rows = data.requirements.flatMap((item) => {
    const ws = item.with_search || {};
    return [
      h("tr", { class: "facts-row" },
        h("td", { class: "nowrap" }, pipLabel(item.label), (castabilityGerman ? ` Zug ${StudioUI.num(item.turn, 0)}` : ` turn ${StudioUI.num(item.turn, 0)}`)),
        h("td", { class: "num", title: (castabilityGerman ? `mindestens ${StudioUI.num(item.turn, 0)} Länder unter ${StudioUI.num(item.draws, 0)} Karten` : `at least ${StudioUI.num(item.turn, 0)} lands among ${StudioUI.num(item.draws, 0)} cards`) }, castPct(item.p_land_drops)),
        h("td", { class: "num", title: castConditionText(item.condition) }, castPct(item.p_colours_given_lands)),
        h("td", { class: "num", title: (castabilityGerman ? `${castConditionText(item.condition)}; Suchländer zählen unter der folgenden Annahme` : `${castConditionText(item.condition)}; fetch lands count under the assumption below`) }, castPct(ws.p_colours_given_lands)),
        h("td", { class: "num" }, castSources(item.sources)),
        h("td", { class: "num" }, castSources(ws.sources, item.sources))),
      h("tr", { class: "facts-basis" }, h("td", { colspan: 6, class: "note" }, names(item.cards))),
    ];
  });
  const hand = data.opening_hand;
  const keepable = StudioZahl.index(data.zahlen).get("cast.opening_hand.p_keepable");
  const notes = [];
  const searchCount = data.land_classes && data.land_classes.counts ? data.land_classes.counts.suchland || 0 : 0;
  if (data.lands_without_coloured_mana) notes.push((castabilityGerman ? `${StudioUI.num(data.lands_without_coloured_mana, 0)} Länder erzeugen laut Kartendaten kein farbiges Mana; direkt zählen sie nicht als Quelle${searchCount ? `, davon ${StudioUI.num(searchCount, 0)} Suchländer in „mit Suchland“` : ""}.` : `${StudioUI.num(data.lands_without_coloured_mana, 0)} lands produce no colored mana according to card data, and do not count as direct sources${searchCount ? `, including ${StudioUI.num(searchCount, 0)} fetch lands included in “with fetch lands”` : ""}.`));
  if (data.lands_unknown_colours) notes.push((castabilityGerman ? `${StudioUI.num(data.lands_unknown_colours, 0)} Länder ohne Kartendaten: Farben unbekannt, nicht als Quelle gezählt – die Farbwerte sind darum eher zu niedrig.` : `${StudioUI.num(data.lands_unknown_colours, 0)} lands have no card data. Their colors are unknown and they do not count as sources, so color access may be underestimated.`));
  if (data.cards_unknown_mana_value) notes.push((castabilityGerman ? `${StudioUI.num(data.cards_unknown_mana_value, 0)} Karten mit unbekanntem Manawert: ohne eigene Farbanforderung, in den Ziehungen als Karten ohne frühe Aktion gezählt.` : `${StudioUI.num(data.cards_unknown_mana_value, 0)} cards with unknown mana value are counted as cards without an early play and are not given a color requirement.`));
  if (data.hybrid_or_phyrexian_cards.length) notes.push((castabilityGerman ? `Hybrid- und Phyrexia-Symbole nicht eingerechnet bei: ${data.hybrid_or_phyrexian_cards.join(", ")}.` : `Hybrid and Phyrexian symbols excluded for: ${data.hybrid_or_phyrexian_cards.join(", ")}.`));
  return [
    h("h3", {}, (castabilityGerman ? "Farben auf Kurve (bedingt auf Land-Drops)" : "On-curve colors (conditional on land drops)")),
    h("p", { class: "note" }, (castabilityGerman ? `Je Farbanforderung: Wahrscheinlichkeit, bis zum Zug des Manawerts genug Länder zu haben (Land-Drops), und – nur unter diesen Ziehungen – die nötigen Quellen der Farbe(n), einmal direkt und einmal mit Suchländern. ${StudioUI.num(data.lands, 0)} Länder in ${StudioUI.num(data.main_cards, 0)} Karten.` : `For each color requirement: the probability of enough lands by the mana-value turn, and, among those draws only, the chance of the required colored sources, with direct sources alone or with fetch lands. ${StudioUI.num(data.lands, 0)} lands in ${StudioUI.num(data.main_cards, 0)} cards.`)),
    ...commanderNodes(h, data.commander),
    h("div", { class: "table-wrap" }, h("table", { id: "castability" },
      h("thead", {}, h("tr", {}, h("th", {}, (castabilityGerman ? "Kosten" : "Cost")),
        h("th", { class: "num" }, (castabilityGerman ? "Land-Drops" : "Land drops")), h("th", { class: "num", title: (castabilityGerman ? "nur unter den Ziehungen mit genug Land-Drops, ohne Suchländer" : "Among draws with enough land drops, excluding fetch lands") }, (castabilityGerman ? "Farben direkt*" : "Direct colors*")),
        h("th", { class: "num", title: (castabilityGerman ? "nur unter den Ziehungen mit genug Land-Drops, Suchländer als Quelle (Annahme unten)" : "Among draws with enough land drops, counting fetch lands as sources (see assumption below)") }, (castabilityGerman ? "Farben mit Suchland*" : "Colors with fetch lands*")),
        h("th", { class: "num" }, (castabilityGerman ? "Quellen direkt" : "Direct sources")), h("th", { class: "num", title: (castabilityGerman ? "Länder mit eigener Farbe plus Suchländer (Annahme unten)" : "Lands that produce the color, plus fetch lands (see assumption below)") }, (castabilityGerman ? "Quellen über Suchland" : "Sources with fetch lands")))),
      h("tbody", {}, rows))),
    h("p", { class: "note" }, (castabilityGerman ? "* Farben: Anteil mit den nötigen farbigen Quellen unter den Ziehungen, die bis zum Zug genug Länder haben. Quellen: nur Länder. „direkt“: Länder mit eigener Farbe; „mit Suchland“: zusätzlich Suchländer unter der Annahme unten." : "* Colors: share of draws with the necessary colored sources among draws with enough lands by the given turn. Only lands count as sources. “Direct” includes lands that produce the color themselves; “with fetch lands” also includes fetch lands under the assumption below.")),
    ...landClassNodes(h, data.land_classes),
    ...tappedNodes(h, data.tapped, data.colour_access),
    h("p", { id: "opening-hand" }, `Keepable opening hand (${castHandRuleText(hand.rule)}): `, keepable ? StudioZahl.knoten(h, keepable) : castPct(hand.p_keepable), (castabilityGerman ? ` – aus ${StudioUI.num(hand.lands, 0)} Ländern, ${StudioUI.num(hand.early_actions, 0)} frühen Aktionen und ${StudioUI.num(hand.other_cards, 0)} weiteren Karten, 7 Karten, ohne Mulligan.` : ` – from ${StudioUI.num(hand.lands, 0)} lands, ${StudioUI.num(hand.early_actions, 0)} early plays, and ${StudioUI.num(hand.other_cards, 0)} other cards; 7 cards, no mulligan.`)),
    notes.length ? h("ul", { class: "note" }, notes.map((text) => h("li", {}, text))) : "",
    ...landCountNodes(h, data.land_count_table),
    ...(data.hand_roles ? handRoleNodes(h, data.hand_roles, roleName || ((key) => key)) : []),
    h("p", { class: "note" }, CAST_METHOD + " ", h("a", { href: data.source, target: "_blank", rel: "noreferrer noopener", referrerpolicy: "no-referrer" }, (castabilityGerman ? "Methodik (Karsten 2022)" : "Method (Karsten 2022)"))),
  ];
}

// deps: { h, api, entries, fail, open(card_id), token(), isCurrent(token),
//          card(card_id), cardImageUrl(card) }
async function renderCastability(body, deps) {
  const { h } = deps;
  const busy = typeof StudioUI !== "undefined" && StudioUI.createBusyView
    ? StudioUI.createBusyView({
        title: (castabilityGerman ? "Farben auf Kurve werden berechnet …" : "Calculating on-curve colors …"),
        subtitle: (castabilityGerman ? "Hypergeometrische Zieh-Wahrscheinlichkeiten je Landzug." : "Calculating hypergeometric draw probabilities by land drop."),
        lines: 2,
        compact: true,
      })
    : null;
  const box = h("div", { id: "castability-box" }, busy ? busy.el : h("p", { class: "muted" }, (castabilityGerman ? "Farben auf Kurve werden berechnet …" : "Calculating on-curve colors …")));
  const handSection = h("div", { id: "sample-hand-section" });
  const goldfishSection = h("div", { id: "goldfish-section", class: "goldfish-box" });
  body.append(box, handSection, goldfishSection);
  const token = deps.token();
  const goldfish = renderGoldfish(goldfishSection, deps);
  try {
    const data = await deps.api("/api/castability", "POST", { cards: deps.entries() });
    if (!deps.isCurrent(token)) return;
    box.replaceChildren(...castabilityNodes(h, data, deps.open, deps.roleName));
    goldfish.setMirror(data);
  } catch (error) {
    if (!deps.isCurrent(token)) return;
    box.replaceChildren(h("p", { class: "warn" }, (castabilityGerman ? "Die Farb-Wahrscheinlichkeiten konnten nicht berechnet werden." : "Could not calculate color probabilities.")));
    deps.fail(error);
  } finally {
    if (busy) busy.stop();
  }
  const st = { seed: 1, mulligans: 0, drawSteps: 0, bottom: [] };
  let handTicket = 0; // quick clicks: only the newest hand is shown
  async function loadSampleHand() {
    const mine = ++handTicket;
    try {
      const res = await deps.api("/api/sample-hand", "POST", { cards: deps.entries(), seed: st.seed, mulligans: st.mulligans, draw_steps: st.drawSteps, bottom_indices: st.bottom });
      if (mine === handTicket && deps.isCurrent(token)) renderSampleHandUI(res);
    } catch (_) {
      if (mine === handTicket && deps.isCurrent(token)) handSection.replaceChildren(h("p", { class: "warn" }, (castabilityGerman ? "Beispielhand konnte nicht gezogen werden." : "Could not draw a sample hand.")));
    }
  }
  function renderSampleHandUI(res) {
    const sum = res.summary || {};
    const sourcesStr = Object.entries(sum.kept_land_sources || {}).filter(([, cnt]) => cnt > 0).map(([col, cnt]) => `${col} ${StudioUI.num(cnt, 0)}`).join(" · ") || (castabilityGerman ? "keine" : "none");
    const rows = (res.hand || []).map((c) => {
      const isBot = Boolean(c.bottomed);
      const statusTxt = c.is_land ? (castabilityGerman ? `Land (${(c.produced_colours || []).join("") || "farblos/unbekannt"})` : `Land (${(c.produced_colours || []).join("") || "colorless / unknown"})`) : (c.castable_from_kept_lands === true ? (castabilityGerman ? "Länder & Farben in Hand" : "lands and colors in hand") : (c.castable_from_kept_lands === false ? (castabilityGerman ? "Quelle/Land fehlt noch" : "still missing a source or land") : (castabilityGerman ? "unbekannt" : "unknown")));
      return h("tr", { class: isBot ? "muted" : "" },
        h("td", {}, h("a", { href: "#", class: "nm", onclick: (e) => { e.preventDefault(); deps.open(c.card_id); } }, c.name), isBot ? " " : "", isBot ? h("span", { class: "badge" }, (castabilityGerman ? "unter Bibliothek" : "bottom of library")) : ""),
        h("td", { class: "note" }, c.mana_cost || "—"), h("td", { class: "note" }, c.type_line || "—"), h("td", { class: "note" }, statusTxt),
        h("td", {}, h("button", { type: "button", class: "secondary", onclick: () => { const idx = Number(c.index); st.bottom = st.bottom.includes(idx) ? st.bottom.filter((x) => x !== idx) : [...st.bottom, idx]; loadSampleHand(); } }, isBot ? (castabilityGerman ? "Behalten" : "Keep") : (castabilityGerman ? "Unter Bibliothek" : "Put on bottom"))));
    });
    const extraRows = (res.extra_draws || []).map((c) => h("tr", {},
      h("td", {}, (castabilityGerman ? `Zug ${StudioUI.num(c.turn_drawn, 0)}: ` : `Turn ${StudioUI.num(c.turn_drawn, 0)}: `), h("a", { href: "#", class: "nm", onclick: (e) => { e.preventDefault(); deps.open(c.card_id); } }, c.name)),
      h("td", { class: "note" }, c.mana_cost || "—"), h("td", { class: "note" }, c.type_line || "—"),
      h("td", { class: "note" }, c.is_land ? (castabilityGerman ? `Land (${(c.produced_colours || []).join("") || "farblos/unbekannt"})` : `Land (${(c.produced_colours || []).join("") || "colorless / unknown"})`) : (c.castable_by_turn_drawn === true ? (castabilityGerman ? "wirfbar mit gezogenen Ländern" : "castable with drawn lands") : (c.castable_by_turn_drawn === false ? (castabilityGerman ? "Quelle/Land fehlt noch" : "still missing a source or land") : (castabilityGerman ? "unbekannt" : "unknown")))),
      h("td", { class: "note" }, (castabilityGerman ? "gezogen" : "drawn"))));
    handSection.replaceChildren(
      h("h3", {}, (castabilityGerman ? "Starthand- & London-Mulligan-Simulator (Modellrechnung)" : "Opening hand and London mulligan (calculation model)")),
      h("p", { class: "note" }, `Deterministic sample hand with an explicit seed and London mulligans (first Commander mulligan free). Only drawn lands count for the source check. Library: ${StudioUI.num(res.library_size || 0, 0)} cards.`),
      h("div", { class: "row" },
        h("label", { class: "note" }, "Seed: ", h("input", { id: "sample-hand-seed", type: "number", min: "0", value: String(st.seed), onchange: (e) => { st.seed = Math.max(0, parseInt(e.target.value, 10) || 0); st.mulligans = 0; st.drawSteps = 0; st.bottom = []; loadSampleHand(); } })),
        h("button", { id: "sample-hand-new", type: "button", onclick: () => { st.seed += 1; st.mulligans = 0; st.drawSteps = 0; st.bottom = []; loadSampleHand(); } }, (castabilityGerman ? "Neue Starthand (Seed +1)" : "New hand (seed +1)")),
        h("button", { id: "sample-hand-mulligan", type: "button", class: "secondary", onclick: () => { st.mulligans = Math.min(7, st.mulligans + 1); st.drawSteps = 0; st.bottom = []; loadSampleHand(); } }, (castabilityGerman ? `London-Mulligan (${StudioUI.num(st.mulligans, 0)})` : `London mulligan (${StudioUI.num(st.mulligans, 0)})`)),
        h("button", { id: "sample-hand-draw", type: "button", class: "secondary", onclick: () => { st.drawSteps = Math.min(10, st.drawSteps + 1); loadSampleHand(); } }, (castabilityGerman ? `+1 Karte ziehen (${StudioUI.num(st.drawSteps, 0)})` : `Draw one card (${StudioUI.num(st.drawSteps, 0)})`))),
      h("p", { id: "sample-hand-summary", class: "note" },
        (castabilityGerman ? `Behalten: ${StudioUI.num(sum.kept_cards || 0, 0)} Karten (Pflicht unter Bibliothek bei Mulligan ${StudioUI.num(res.mulligans || 0, 0)}: ${StudioUI.num(res.bottom_required || 0, 0)}, gewählt: ${StudioUI.num((res.bottom_indices || []).length, 0)}) · Länder: ${StudioUI.num(sum.lands_in_kept || 0, 0)} (Quellen: ${sourcesStr}) · Frühe Aktionen (MV ≤ 2): ${StudioUI.num(sum.early_actions_in_kept || 0, 0)} · Aus Handländern gedeckte Nichtländer: ${StudioUI.num(sum.castable_nonlands_in_kept || 0, 0)} / ${StudioUI.num(sum.nonlands_in_kept || 0, 0)}${sum.unknown_nonlands_in_kept ? ` (unbekannt: ${StudioUI.num(sum.unknown_nonlands_in_kept, 0)})` : ""}` : `Keep: ${StudioUI.num(sum.kept_cards || 0, 0)} cards (cards to put on the bottom at mulligan ${StudioUI.num(res.mulligans || 0, 0)}: ${StudioUI.num(res.bottom_required || 0, 0)}, selected: ${StudioUI.num((res.bottom_indices || []).length, 0)}) · Lands: ${StudioUI.num(sum.lands_in_kept || 0, 0)} (sources: ${sourcesStr}) · Early plays (MV ≤ 2): ${StudioUI.num(sum.early_actions_in_kept || 0, 0)} · Nonland cards supported by lands in hand: ${StudioUI.num(sum.castable_nonlands_in_kept || 0, 0)} / ${StudioUI.num(sum.nonlands_in_kept || 0, 0)}${sum.unknown_nonlands_in_kept ? ` (unknown: ${StudioUI.num(sum.unknown_nonlands_in_kept, 0)})` : ""}`)),
      h("div", { class: "table-wrap" }, h("table", { id: "sample-hand-table" },
        h("thead", {}, h("tr", {}, h("th", {}, (castabilityGerman ? "Karte" : "Card")), h("th", {}, (castabilityGerman ? "Kosten" : "Cost")), h("th", {}, (castabilityGerman ? "Typ" : "Type")), h("th", {}, (castabilityGerman ? "Quellen-Check" : "Source check")), h("th", {}, (castabilityGerman ? "Mulligan-Auswahl" : "Mulligan choice")))),
        h("tbody", {}, [...rows, ...extraRows]))));
  }
  await loadSampleHand();
}


// ---------- Goldfish-Light (B3): interactive starting-hand simulation ----------
// Pure combinatorics over the locally known deck list: a seeded shuffle draws cards, nothing
// is played out, no rules engine, no backend, no game. The exact percentages mirror the
// hypergeometric calculation above (deck counts from the castability payload, the same
// formulas as opening_hands / role_in_hand in castability.py); the drawn hands themselves are
// only ever described as drawn, never estimated.

const GOLDFISH_LABEL = "Starting-hand simulation — not a game, counts in no simulation result";
const GOLDFISH_EXERCISE_NOTE = (castabilityGerman ? "Starthand-Simulation: kein Spiel, zählt in keinem Simulationsergebnis" : "This exercise is not a game and is not included in simulation results.");
const GOLDFISH_SEED_NOTE = (castabilityGerman ? "Beispielhand und Goldfish ziehen unabhängig; gleiche Seed-Nummer = andere Hand" : "Sample hand and Goldfish draw independently. The same seed gives a different hand in each exercise.");
const GOLDFISH_MAX_TURN = 4; // turn draws 1..4 (product convention: 7 + turn cards seen)

// mulberry32: small deterministic PRNG so every draw is reproducible from its seed.
function goldfishRng(seed) {
  let a = (Number(seed) >>> 0) || 0;
  return function () {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function goldfishShuffle(cards, rng) {
  const out = [...cards];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = out[i]; out[i] = out[j]; out[j] = tmp;
  }
  return out;
}

// One library entry per physical copy, commander excluded, stable base order by card_id —
// the same library construction as draw_sample_hand in castability.py. A land is a card whose
// front face type line names Land (the backend rule); an unknown mana value is never an
// early action.
function goldfishLibrary(entries, cardFor) {
  const copies = [];
  for (const entry of entries || []) {
    if (!entry || entry.zone === "commander") continue;
    const found = typeof cardFor === "function" ? cardFor(entry.card_id) : null;
    const card = found || { card_id: entry.card_id, name: entry.card_id };
    const typeLine = typeof card.type_line === "string" ? card.type_line : "";
    const mv = card.mana_value === null || card.mana_value === undefined ? null : Number(card.mana_value);
    const qty = Math.max(0, Number(entry.quantity) || 0);
    for (let i = 0; i < qty; i++) {
      copies.push({
        card_id: entry.card_id,
        name: card.name || card.oracle_name || entry.card_id,
        type_line: typeLine,
        mana_cost: card.mana_cost || "",
        mana_value: mv,
        is_land: typeLine.split(" // ")[0].includes("Land"),
        card,
      });
    }
  }
  copies.sort((a, b) => (a.card_id < b.card_id ? -1 : a.card_id > b.card_id ? 1 : 0));
  return copies;
}

// Frühe Aktion (early action): a nonland card of mana value at most 2 (EARLY_ACTION_MAX_MV in castability.py).
function goldfishIsEarly(card) {
  return !card.is_land && card.mana_value !== null && card.mana_value <= 2;
}

// Counts of a drawn set of cards; keepable is the exact opening-hand rule of opening_hands
// (2 to 4 lands and at least one early action), applied to the drawn cards as a count.
function goldfishHandStats(cards) {
  const lands = cards.filter((c) => c.is_land).length;
  const early = cards.filter(goldfishIsEarly).length;
  return { cards: cards.length, lands, early, keepable: lands >= 2 && lands <= 4 && early >= 1 };
}

// Exact integer binomial for the sizes used here (draws of at most 10 from about 100 cards
// stay far below 2^53, so every intermediate is an exact integer).
function goldfishComb(n, k) {
  if (n < 0 || k < 0 || k > n) return 0;
  const kk = Math.min(k, n - k);
  let result = 1;
  for (let i = 1; i <= kk; i++) result = (result * (n - kk + i)) / i;
  return result;
}

// P(at least one of `successes` cards in `draws` draws from `library`) — mirrors role_in_hand.
function goldfishAtLeastOne(library, successes, draws) {
  if (draws < 0 || library < draws || successes < 0 || successes > library) return null;
  const total = goldfishComb(library, draws);
  return total ? (total - goldfishComb(library - successes, draws)) / total : null;
}

// P(exactly k lands in `draws` draws) for k = 0..draws — the land distribution of a hand.
function goldfishLandDistribution(library, lands, draws) {
  const total = goldfishComb(library, draws);
  const out = [];
  for (let k = 0; k <= draws; k++) {
    out.push(total ? (goldfishComb(lands, k) * goldfishComb(library - lands, draws - k)) / total : null);
  }
  return out;
}

// P(keepable opening hand) from the deck counts — mirrors opening_hands in castability.py.
function goldfishKeepableShare(lands, early, other) {
  const total = goldfishComb(lands + early + other, 7);
  if (!total) return null;
  let keep = 0;
  for (let landCount = 2; landCount <= 4; landCount++) {
    const rest = 7 - landCount;
    keep += goldfishComb(lands, landCount) * (goldfishComb(early + other, rest) - goldfishComb(other, rest));
  }
  return keep / total;
}

// One deal of the goldfish: a seeded shuffle plus the London bottom count of the product's
// sample-hand model (first Commander mulligan free: bottom mulligans - 1, never more than
// the hand can give up).
function goldfishDeal(library, seed, mulligans) {
  const mull = Math.max(0, Math.min(7, Number(mulligans) || 0));
  const order = goldfishShuffle(library, goldfishRng((Number(seed) || 0) * 1000 + mull));
  const handSize = Math.min(7, order.length);
  const bottomRequired = Math.min(Math.max(0, mull - 1), Math.max(0, handSize - 1));
  return { order, bottomRequired, mulligans: mull };
}

// The kept hand of a deal: the first 7 shuffled cards minus the bottomed indices.
function goldfishKept(order, bottomed) {
  const set = bottomed instanceof Set ? bottomed : new Set(bottomed || []);
  return order.slice(0, 7).filter((_, index) => !set.has(index));
}

// One hand of the ten-hand series: the first 10 positions of a fresh shuffle (the opening 7
// plus the turn 2 / turn 3 looks at 9 and 10 cards seen, the product's draw convention).
function goldfishSeriesHand(library, rng) {
  const seen = goldfishShuffle(library, rng).slice(0, 10);
  const opening = seen.slice(0, 7);
  return {
    opening,
    stats: goldfishHandStats(opening),
    earlyByTurn2: seen.slice(0, 9).some(goldfishIsEarly),
    earlyByTurn3: seen.some(goldfishIsEarly),
    names: opening.map((c) => c.name),
  };
}

function goldfishSeries(library, seed, count = 10) {
  const rng = goldfishRng(seed);
  const hands = [];
  for (let i = 0; i < count; i++) hands.push(goldfishSeriesHand(library, rng));
  const landDist = {};
  let keepable = 0, byTurn2 = 0, byTurn3 = 0;
  for (const hand of hands) {
    landDist[hand.stats.lands] = (landDist[hand.stats.lands] || 0) + 1;
    if (hand.stats.keepable) keepable++;
    if (hand.earlyByTurn2) byTurn2++;
    if (hand.earlyByTurn3) byTurn3++;
  }
  return { hands, landDist, keepable, earlyByTurn2: byTurn2, earlyByTurn3: byTurn3, count: hands.length };
}

const StudioGoldfish = {
  LABEL: GOLDFISH_LABEL, MAX_TURN: GOLDFISH_MAX_TURN,
  goldfishRng, goldfishShuffle, goldfishLibrary, goldfishIsEarly, goldfishHandStats,
  goldfishComb, goldfishAtLeastOne, goldfishLandDistribution, goldfishKeepableShare,
  goldfishDeal, goldfishKept, goldfishSeriesHand, goldfishSeries,
};
if (typeof module !== "undefined") module.exports = StudioGoldfish;

function goldfishImg(deps, c) {
  const { h } = deps;
  if (typeof deps.cardImageUrl !== "function" || !c.card) return h("span", { class: "muted" }, c.name);
  const img = h("img", { class: "goldfish-img", loading: "lazy", referrerpolicy: "no-referrer", alt: c.name, src: deps.cardImageUrl(c.card) });
  img.addEventListener("error", () => img.replaceWith(h("span", { class: "muted", title: (castabilityGerman ? "Kein Bild geladen (offline)" : "No image loaded (offline)") }, c.name)), { once: true });
  return img;
}

// The interactive surface. Returns { setMirror(data) }: the castability payload fills the
// exact values in once it has loaded; the draws themselves never wait for it.
function renderGoldfish(section, deps) {
  const { h } = deps;
  const library = goldfishLibrary(deps.entries(), typeof deps.card === "function" ? deps.card : null);
  const st = { seed: 1, mulligans: 0, order: [], required: 0, bottomed: new Set(), turns: 0, phase: "keep", series: null, mirror: null };
  const controls = h("div", { class: "goldfish-controls" });
  const fanBox = h("div", {});
  const summaryBox = h("div", {});
  const exactBox = h("div", {});
  const seriesBox = h("div", {});
  section.replaceChildren(
    h("h3", {}, (castabilityGerman ? "Goldfish — Starthand-Test" : "Goldfish — opening-hand test")),
    h("p", {}, h("span", { class: "pill warn" }, castabilityGerman ? "Starthand-Simulation – kein Spiel, zählt in keinem Simulationsergebnis" : GOLDFISH_LABEL)),
    h("p", { class: "note" }, GOLDFISH_EXERCISE_NOTE),
    controls,
    h("p", { class: "note", id: "goldfish-seed-note" }, GOLDFISH_SEED_NOTE),
    fanBox, summaryBox, exactBox, seriesBox,
    h("p", { class: "note" }, (castabilityGerman ? "Die Karten werden mit einem Seed-Mischen aus der Deckliste gezogen; nichts wird gespielt und kein Spiel simuliert. Die Prozentwerte sind die exakten hypergeometrischen Werte der Farb-Berechnung oben (gleiche Kartenzahlen, gleiche Formeln); die gezogenen Hände werden genau so beschrieben, wie sie gezogen wurden, nie geschätzt." : "Cards are drawn from a seeded shuffle of the deck list. No cards are played and no game is simulated. Percentages are the exact hypergeometric values from the color calculation above (same counts and formulas). Sampled hands are described as drawn, without estimation.")));
  if (!library.length) {
    summaryBox.replaceChildren(h("p", { class: "warn" }, (castabilityGerman ? "Noch keine Karten in der Deckliste — der Goldfish zieht aus der Deckliste." : "Add cards to the deck list to use Goldfish.")));
    return { setMirror() {} };
  }

  function deal(mulligans) {
    const dealt = goldfishDeal(library, st.seed, mulligans);
    st.mulligans = dealt.mulligans;
    st.order = dealt.order;
    st.required = dealt.bottomRequired;
    st.bottomed = new Set();
    st.turns = 0;
    st.phase = st.required > 0 ? "bottom" : "keep";
    paint();
  }

  function tile(item) {
    const c = item.card;
    const bottomed = !item.drawn && st.bottomed.has(item.index);
    const badges = [];
    if (c.is_land) badges.push("Land");
    if (goldfishIsEarly(c)) badges.push((castabilityGerman ? "Frühe Aktion" : "Early play"));
    if (item.drawn) badges.push((castabilityGerman ? `Zug-${StudioUI.num(item.drawn, 0)}-Karte` : `Turn ${StudioUI.num(item.drawn, 0)} draw`));
    if (bottomed) badges.push((castabilityGerman ? "Unter der Bibliothek" : "Bottom of library"));
    const kids = [
      goldfishImg(deps, c),
      h("div", { class: "goldfish-card-name" }, h("a", { href: "#", class: "nm", onclick: (e) => { e.preventDefault(); deps.open(c.card_id); } }, c.name)),
    ];
    if (badges.length) kids.push(h("div", { class: "goldfish-badges" }, badges.map((b) => h("span", { class: "badge" }, b))));
    if (!item.drawn && st.phase === "bottom") {
      kids.push(h("button", { type: "button", class: "secondary", onclick: () => {
        if (st.bottomed.has(item.index)) st.bottomed.delete(item.index);
        else if (st.bottomed.size < st.required) st.bottomed.add(item.index);
        paint();
      } }, bottomed ? (castabilityGerman ? "Behalten" : "Keep") : (castabilityGerman ? "Unter Bibliothek" : "Put on bottom")));
    }
    const node = h("div", { class: "goldfish-card" + (bottomed ? " goldfish-bottomed" : "") }, kids);
    return node;
  }

  function paint() {
    const hand = st.order.slice(0, 7);
    const drawn = st.order.slice(7, 7 + st.turns);
    const seedInput = h("input", { id: "goldfish-seed", type: "number", min: "0", value: String(st.seed), onchange: (e) => { st.seed = Math.max(0, parseInt(e.target.value, 10) || 0); st.series = null; seriesBox.replaceChildren(); deal(0); } });
    const canDraw = st.phase === "keep" && st.turns < GOLDFISH_MAX_TURN && 7 + st.turns < st.order.length;
    controls.replaceChildren(
      h("label", { class: "note" }, "Seed: ", seedInput),
      h("button", { id: "goldfish-new", type: "button", onclick: () => { st.seed += 1; st.series = null; seriesBox.replaceChildren(); deal(0); } }, (castabilityGerman ? "Neue Hand (Seed +1)" : "New hand (seed +1)")),
      h("button", { id: "goldfish-mulligan", type: "button", class: "secondary", onclick: () => deal(st.mulligans + 1) }, `Mulligan (${StudioUI.num(st.mulligans, 0)})`),
      h("button", { id: "goldfish-draw", type: "button", class: "secondary", ...(canDraw ? {} : { disabled: true }), onclick: () => { st.turns += 1; paint(); } },
        st.turns >= GOLDFISH_MAX_TURN ? (castabilityGerman ? "Zug 4 erreicht" : "Turn 4 reached") : (castabilityGerman ? `Zug ${StudioUI.num(st.turns + 1, 0)} ziehen` : `Draw for turn ${StudioUI.num(st.turns + 1, 0)}`)),
      h("button", { id: "goldfish-series", type: "button", class: "secondary", onclick: () => { st.series = goldfishSeries(library, st.seed + 500000); paintSeries(); } }, (castabilityGerman ? "10 Hände ziehen (Serie)" : "Draw 10 hands (series)")));
    const items = [
      ...hand.map((card, index) => ({ card, index, drawn: 0 })),
      ...drawn.map((card, j) => ({ card, index: 7 + j, drawn: j + 1 })),
    ];
    fanBox.replaceChildren(h("div", { class: "goldfish-fan" }, items.map((item) => tile(item))));
    const summary = [];
    if (st.phase === "bottom") {
      summary.push(h("p", { id: "goldfish-summary", class: "note" },
        (castabilityGerman ? `Mulligan ${StudioUI.num(st.mulligans, 0)} (Modell: London-Mulligan mit dem freien ersten Commander-Mulligan, wie bei der Beispielhand oben): ${StudioUI.num(st.required, 0)} Karte(n) unter die Bibliothek legen — ${StudioUI.num(st.bottomed.size, 0)} von ${StudioUI.num(st.required, 0)} gewählt.` : `Mulligan ${StudioUI.num(st.mulligans, 0)} (London mulligan model, with the first Commander mulligan free, as in the sample hand above): put ${StudioUI.num(st.required, 0)} cards on the bottom of the library — ${StudioUI.num(st.bottomed.size, 0)} of ${StudioUI.num(st.required, 0)} selected.`)));
      summary.push(h("button", { id: "goldfish-keep", type: "button", ...(st.bottomed.size === st.required ? {} : { disabled: true }), onclick: () => { st.phase = "keep"; paint(); } },
        (castabilityGerman ? `${StudioUI.num(hand.length - st.required, 0)} Karten behalten` : `${StudioUI.num(hand.length - st.required, 0)} cards to keep`)));
    } else {
      const kept = goldfishKept(st.order, st.bottomed);
      const ks = goldfishHandStats(kept);
      summary.push(h("p", { id: "goldfish-summary", class: "note" },
        (castabilityGerman ? `Behaltene Hand: ${StudioUI.num(ks.cards, 0)} Karten · Länder: ${StudioUI.num(ks.lands, 0)} · frühe Aktionen (Nicht-Land, Manawert höchstens 2): ${StudioUI.num(ks.early, 0)} · behaltbar nach der exakten Regel oben (2–4 Länder und mindestens eine frühe Aktion): ${ks.keepable ? "ja" : "nein"}.` : `Kept hand: ${StudioUI.num(ks.cards, 0)} cards · lands: ${StudioUI.num(ks.lands, 0)} · early plays (nonland, mana value at most 2): ${StudioUI.num(ks.early, 0)} · keepable under the exact rule above (2–4 lands and at least one early play): ${ks.keepable ? "yes" : "no"}.`)));
      if (st.turns > 0) {
        const seen = goldfishHandStats([...kept, ...drawn]);
        summary.push(h("p", { id: "goldfish-seen", class: "note" },
          (castabilityGerman ? `Nach ${StudioUI.num(st.turns, 0)} Zugkarte(n): ${StudioUI.num(seen.cards, 0)} Karten (behalten + gezogen) · ${StudioUI.num(seen.lands, 0)} Länder · ${StudioUI.num(seen.early, 0)} frühe Aktionen.` : `After ${StudioUI.num(st.turns, 0)} turn draws: ${StudioUI.num(seen.cards, 0)} cards (kept + drawn) · ${StudioUI.num(seen.lands, 0)} lands · ${StudioUI.num(seen.early, 0)} early plays.`)));
      }
    }
    summaryBox.replaceChildren(...summary);
    paintExact();
  }

  function paintExact() {
    const oh = st.mirror;
    if (!oh) {
      exactBox.replaceChildren(h("p", { id: "goldfish-exact", class: "note" }, (castabilityGerman ? "Exakte Werte für dieses Deck: unbekannt (die Farb-Berechnung oben ist noch nicht geladen)." : "Exact values for this deck: unknown (color calculation above has not loaded).")));
      return;
    }
    const total = (oh.lands || 0) + (oh.early_actions || 0) + (oh.other_cards || 0);
    exactBox.replaceChildren(h("p", { id: "goldfish-exact", class: "note" },
      (castabilityGerman ? `Exakt für dieses Deck (Farb-Berechnung oben): behaltbare Starthände ${castPct(oh.p_keepable)} — aus ${StudioUI.num(oh.lands, 0)} Ländern, ${StudioUI.num(oh.early_actions, 0)} frühen Aktionen und ${StudioUI.num(oh.other_cards, 0)} übrigen Karten in ${StudioUI.num(total, 0)} Karten.` : `Exact for this deck (color calculation above): keepable opening hands ${castPct(oh.p_keepable)}, with ${StudioUI.num(oh.lands, 0)} lands, ${StudioUI.num(oh.early_actions, 0)} early plays, and ${StudioUI.num(oh.other_cards, 0)} other cards in ${StudioUI.num(total, 0)} cards.`)));
  }

  function paintSeries() {
    const s = st.series;
    if (!s) { seriesBox.replaceChildren(); return; }
    const nodes = [
      h("h4", {}, (castabilityGerman ? "Zehn gezogene Hände (Serie)" : "Ten drawn hands (series)")),
      h("p", { class: "note" }, (castabilityGerman ? "Die Zählungen beschreiben diese 10 gezogenen Hände (Seed-Mischen, keine Mulligans). Die exakten Werte darunter sind hypergeometrisch — dieselbe Berechnung wie bei den Farbwerten oben, keine Schätzung aus den 10 Ziehungen." : "The counts describe the ten hands drawn (seeded shuffle, no mulligans). The exact values below are hypergeometric, the same calculation as the color values above, not estimates from ten draws.")),
      ...s.hands.map((hand, i) => h("p", { class: "note goldfish-series-row" },
        (castabilityGerman ? `Hand ${StudioUI.num(i + 1, 0)}: ${StudioUI.num(hand.stats.lands, 0)} Länder · frühe Aktion ${hand.stats.early > 0 ? "ja" : "nein"} · behaltbar ${hand.stats.keepable ? "ja" : "nein"} — ` : `Hand ${StudioUI.num(i + 1, 0)}: ${StudioUI.num(hand.stats.lands, 0)} lands · early play ${hand.stats.early > 0 ? "yes" : "no"} · keepable ${hand.stats.keepable ? "yes" : "no"} — `),
        h("span", { class: "muted" }, hand.names.join(", ")))),
    ];
    const distObserved = [];
    for (let k = 0; k <= 7; k++) distObserved.push((castabilityGerman ? `${StudioUI.num(k, 0)} Länder in ${StudioUI.num(s.landDist[k] || 0, 0)} von 10` : `${StudioUI.num(k, 0)} lands in ${StudioUI.num(s.landDist[k] || 0, 0)} of 10`));
    nodes.push(h("p", { id: "goldfish-series-observed", class: "note" },
      (castabilityGerman ? `Gezogen: ${distObserved.join(" · ")}. Behaltbar in ${StudioUI.num(s.keepable, 0)} von 10 gezogenen Händen · frühe Aktion bis Zug 2 (9 Karten gesehen) in ${StudioUI.num(s.earlyByTurn2, 0)} von 10 · bis Zug 3 (10 Karten gesehen) in ${StudioUI.num(s.earlyByTurn3, 0)} von 10.` : `Drawn: ${distObserved.join(" · ")}. Keepable in ${StudioUI.num(s.keepable, 0)} of 10 drawn hands · early play by turn 2 (9 cards seen) in ${StudioUI.num(s.earlyByTurn2, 0)} of 10 · by turn 3 (10 cards seen) in ${StudioUI.num(s.earlyByTurn3, 0)} of 10.`)));
    const oh = st.mirror;
    if (oh) {
      const total = (oh.lands || 0) + (oh.early_actions || 0) + (oh.other_cards || 0);
      const dist = goldfishLandDistribution(total, oh.lands || 0, 7);
      nodes.push(h("p", { id: "goldfish-series-exact", class: "note" },
        (castabilityGerman ? `Exakt: Landverteilung in 7 Karten — ${dist.map((p, k) => `${StudioUI.num(k, 0)}: ${castPct(p)}`).join(" · ")}. Frühe Aktion bis Zug 2 (9 Karten): ${castPct(goldfishAtLeastOne(total, oh.early_actions || 0, 9))} · bis Zug 3 (10 Karten): ${castPct(goldfishAtLeastOne(total, oh.early_actions || 0, 10))} · behaltbare Starthand: ${castPct(oh.p_keepable)}.` : `Exact: land distribution in 7 cards — ${dist.map((p, k) => `${StudioUI.num(k, 0)}: ${castPct(p)}`).join(" · ")}. Early play by turn 2 (9 cards): ${castPct(goldfishAtLeastOne(total, oh.early_actions || 0, 9))} · by turn 3 (10 cards): ${castPct(goldfishAtLeastOne(total, oh.early_actions || 0, 10))} · keepable opening hand: ${castPct(oh.p_keepable)}.`)));
    } else {
      nodes.push(h("p", { id: "goldfish-series-exact", class: "note" }, (castabilityGerman ? "Exakte Werte: unbekannt (die Farb-Berechnung oben ist noch nicht geladen)." : "Exact values: unknown (color calculation above has not loaded).")));
    }
    seriesBox.replaceChildren(...nodes);
  }

  deal(0);
  return {
    setMirror(data) {
      st.mirror = data && data.opening_hand ? data.opening_hand : null;
      paintExact();
      if (st.series) paintSeries();
    },
  };
}
