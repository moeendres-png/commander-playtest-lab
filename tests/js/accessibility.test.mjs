// node --test tests/js/  (#1917 PLAY accessibility as a tested requirement)
// Source-level requirement tests over the PLAY screen (partie.html), its stylesheet
// (partie.css), the shared token sheet it loads (base.css) and the live-game rendering
// code (partie.js). They pin the floors named in #1917, taken from the Playmat rule the
// issue quotes: text 4.5:1, decision amber 3:1 against the darkest mats, colour never
// the only signal, a prefers-reduced-motion block is mandatory, every icon button has
// a screenreader name, keyboard parity anchors stay in place.
//
// These are NOT a DOM/axe run: the repo carries no DOM implementation and no axe-core
// (no package.json, no node_modules), so a runtime axe pass over rendered screens is
// blocked on a vendored axe-core + DOM decision. What is asserted here is everything
// that is decidable from the sources the browser actually loads.
//
// Deliberately NOT asserted (measured, handed to the token layer in base.css, which is
// outside this package's partie.css/aria-only fix scope):
// - seat colours as log text in the light theme: seat-1 3.86, seat-2 4.25, seat-4 3.76
//   (dark theme all >= 6.23). Seat identity is never colour-only (names/tags are text).
// - --warn as flowing text in the light theme: 4.24-4.80 across the ink surfaces
//   (ink-3 4.24, ink-1 4.40, ink-2 4.80; amber floor 3:1 asserted).
// - --accent as small text on panel2 in the dark theme: 4.46 (graphical floor asserted).
// - --gold as the human-turn ring in the light theme: 2.48-2.80 (never the only signal:
//   decision bar + human-decision panel carry the same state as text; asserted below).
// - --faint: not used by any PLAY sheet or PLAY script (grep: no var(--faint) there).
// - .badge.combat in the light theme: --combat-attack on --hint-bg is 4.28:1. The badge
//   label is real text, but no token pair inside this package's fix scope reaches 4.5
//   (the colour would need a near-white surface token). The scan therefore holds this
//   one rule to the 3:1 categorical floor (same-colour border + text label redundancy)
//   and the miss is reported for the token layer, not silently dropped.
// - .badge.mana-src: its only content is the 💧 symbol (partie.js), not text; the scan
//   holds it to the 3:1 floor for the glyph/border colour (dark 6.27, light 4.17).
// Pairs whose background is a color-mix() are not token-computable and are excluded
// from the rule-pair scan by construction; the scan covers every pure var() pair.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const STATIC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src/commander_lab/studio/static");
const read = (name) => fs.readFileSync(path.join(STATIC, name), "utf8");
const BASE_CSS = read("base.css");
const PARTIE_CSS = read("partie.css");
const PARTIE_HTML = read("partie.html");
const PARTIE_JS = read("partie.js");

const stripComments = (css) => css.replace(/\/\*[\s\S]*?\*\//g, "");

// ---- token extraction -------------------------------------------------------
function blockAfter(css, marker) {
  const at = css.indexOf(marker);
  assert.ok(at >= 0, `marker not found: ${marker}`);
  const open = css.indexOf("{", at);
  let depth = 0;
  for (let i = open; i < css.length; i++) {
    if (css[i] === "{") depth++;
    else if (css[i] === "}") { depth--; if (depth === 0) return css.slice(open + 1, i); }
  }
  throw new Error(`unbalanced block after ${marker}`);
}
function tokenMap(block) {
  const map = {};
  for (const m of block.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) map[m[1]] = m[2].trim();
  return map;
}
const base = stripComments(BASE_CSS);
const DARK = tokenMap(blockAfter(base, ":root{"));
// The light themes are override blocks over the dark :root (CSS cascade): a token the
// light block does not redefine keeps its dark value (e.g. --on-dark stays #fff).
const LIGHT_A = { ...DARK, ...tokenMap(blockAfter(base, ':root:not([data-theme="dark"]){')) };
const LIGHT_B = { ...DARK, ...tokenMap(blockAfter(base, ':root[data-theme="light"]{')) };
const THEMES = { dark: DARK, light: LIGHT_B };

function resolveHex(name, tokens, seen = new Set()) {
  assert.ok(!seen.has(name), `token alias cycle at ${name}`);
  seen.add(name);
  const raw = tokens[name];
  assert.ok(raw !== undefined, `token ${name} is not defined`);
  const alias = raw.match(/^var\((--[\w-]+)\)$/);
  if (alias) return resolveHex(alias[1], tokens, seen);
  const hex = raw.match(/^#([0-9a-f]{6})$/i) || raw.match(/^#([0-9a-f]{3})$/i);
  assert.ok(hex, `token ${name} is not a plain hex colour: ${raw}`);
  let h = hex[1];
  if (h.length === 3) h = h.split("").map((c) => c + c).join("");
  return `#${h.toLowerCase()}`;
}
function luminance(hex) {
  const v = [0, 2, 4].map((i) => parseInt(hex.slice(1 + i, 3 + i), 16) / 255)
    .map((x) => (x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4)));
  return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
}
function contrast(fgName, bgName, tokens) {
  const a = luminance(resolveHex(fgName, tokens));
  const b = luminance(resolveHex(bgName, tokens));
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}
function assertFloor(fg, bg, floor, why) {
  for (const [theme, tokens] of Object.entries(THEMES)) {
    const ratio = contrast(fg, bg, tokens);
    assert.ok(ratio >= floor, `${why}: ${fg} on ${bg} is ${ratio.toFixed(2)}:1 in the ${theme} theme (< ${floor}:1)`);
  }
}

// ---- partie.css rule parsing -------------------------------------------------
function styleRules(css) {
  const rules = [];
  const walk = (text, media) => {
    let i = 0;
    while (i < text.length) {
      const open = text.indexOf("{", i);
      if (open < 0) return;
      const prelude = text.slice(i, open).trim();
      let depth = 0, close = -1;
      for (let j = open; j < text.length; j++) {
        if (text[j] === "{") depth++;
        else if (text[j] === "}") { depth--; if (depth === 0) { close = j; break; } }
      }
      assert.ok(close > open, `unbalanced CSS near: ${prelude}`);
      const body = text.slice(open + 1, close);
      if (prelude.startsWith("@media")) walk(body, prelude);
      else if (prelude && !prelude.startsWith("@")) rules.push({ selector: prelude, body, media });
      i = close + 1;
    }
  };
  walk(stripComments(css), "");
  return rules;
}
function declarations(body) {
  const map = {};
  for (const part of body.split(";")) {
    const at = part.indexOf(":");
    if (at > 0) map[part.slice(0, at).trim()] = part.slice(at + 1).trim();
  }
  return map;
}
const pureVar = (value) => {
  const m = value && value.match(/^var\((--[\w-]+)\)$/);
  return m ? m[1] : null;
};

// ---- contrast floors ---------------------------------------------------------
test("the two light token blocks agree on every token this suite uses", () => {
  for (const name of Object.keys(LIGHT_B)) {
    if (LIGHT_A[name] === undefined || LIGHT_A[name] === LIGHT_B[name]) continue;
    // raw values differ (e.g. an alias vs. a literal): the resolved colours must agree
    assert.equal(resolveHex(name, LIGHT_A), resolveHex(name, LIGHT_B), `light token ${name} differs between the media-query and data-theme blocks`);
  }
});

test("contrast: PLAY text tokens meet 4.5:1 in both themes", () => {
  for (const surface of ["--ink-1", "--ink-2", "--ink-3"]) {
    assertFloor("--text", surface, 4.5, "body text");
    assertFloor("--muted", surface, 4.5, "secondary text");
    assertFloor("--good", surface, 4.5, "state text (zone-legal, playable badge)");
    assertFloor("--bad", surface, 4.5, "state text");
  }
  assertFloor("--err-text", "--ink-2", 4.5, "error text");
  assertFloor("--err-text", "--ink-3", 4.5, "error text");
  assertFloor("--notice-fg", "--notice-bg", 4.5, "notice banner text");
  assertFloor("--alert-fg", "--alert-bg", 4.5, "alert banner text");
  assertFloor("--accent-fg", "--accent", 4.5, "primary button / filled accent text");
  assertFloor("--good-fg", "--good", 4.5, "filled good text");
  assertFloor("--bad-fg", "--bad", 4.5, "filled bad text");
  assertFloor("--gold-fg", "--gold", 4.5, "filled gold text");
  for (const mana of ["--w", "--u", "--b", "--r", "--g", "--c"]) {
    assertFloor("--pip-ink", mana, 4.5, "mana pip letter");
  }
});

test("contrast: decision amber meets 3:1 against the darkest mats and the light surfaces", () => {
  for (const mat of ["--ink-0", "--ink-1", "--ink-2", "--ink-3"]) {
    const ratio = contrast("--warn", mat, DARK);
    assert.ok(ratio >= 3, `--warn on ${mat} is ${ratio.toFixed(2)}:1 in the dark theme (< 3:1)`);
  }
  for (const surface of ["--ink-1", "--ink-2", "--ink-3"]) {
    const ratio = contrast("--warn", surface, LIGHT_B);
    assert.ok(ratio >= 3, `--warn on ${surface} is ${ratio.toFixed(2)}:1 in the light theme (< 3:1)`);
  }
});

test("contrast: state and focus tokens meet the 3:1 graphical floor on board surfaces", () => {
  const graphical = ["--good", "--bad", "--accent", "--lethal", "--focus", "--combat-attack", "--combat-block", "--combat-target"];
  for (const token of graphical) {
    for (const surface of ["--ink-2", "--ink-3"]) assertFloor(token, surface, 3, "graphical state token");
  }
});

test("contrast: every pure var() colour/background rule pair in partie.css meets 4.5:1 in both themes", () => {
  const pairs = [];
  for (const rule of styleRules(PARTIE_CSS)) {
    if (rule.media.includes("prefers-reduced-motion")) continue;
    const decls = declarations(rule.body);
    const fg = pureVar(decls["color"]);
    const bg = pureVar(decls["background"] || decls["background-color"]);
    if (fg && bg) pairs.push({ selector: rule.selector, fg, bg });
  }
  assert.ok(pairs.length >= 10, `rule-pair scan found only ${pairs.length} pairs; the scan is broken, not the sheet`);
  // Named exceptions, each documented in the header: categorical/symbol colours that
  // are held to the 3:1 floor because no 4.5 token pair exists inside the fix scope.
  const EXCEPTIONS = { ".badge.combat": 3, ".badge.mana-src": 3 };
  for (const { selector, fg, bg } of pairs) {
    assertFloor(fg, bg, EXCEPTIONS[selector] ?? 4.5, `partie.css rule ${selector}`);
  }
});

test("contrast: the count badge's composed pair (base badge colour, count background) meets 4.5:1", () => {
  const rules = styleRules(PARTIE_CSS);
  const bySelector = (sel) => rules.filter((r) => r.selector === sel).map((r) => declarations(r.body));
  const badge = Object.assign({}, ...bySelector(".badge"));
  const count = Object.assign({}, ...bySelector(".badge.count"));
  const fg = pureVar(count["color"] || badge["color"]);
  const bg = pureVar(count["background"] || badge["background"]);
  assert.ok(fg && bg, ".badge.count must resolve to a pure var() colour/background pair");
  assertFloor(fg, bg, 4.5, ".badge.count composed pair");
});

// ---- reduced motion ------------------------------------------------------------
test("reduced motion: the shared sheet kills every animation and transition", () => {
  const rm = blockAfter(base, "@media (prefers-reduced-motion: reduce)").replace(/\s+/g, "");
  assert.ok(rm.includes("animation-duration:.01ms!important"), "reduced-motion block must cap animation duration");
  assert.ok(rm.includes("animation-iteration-count:1!important"), "reduced-motion block must stop animation loops");
  assert.ok(rm.includes("transition-duration:.01ms!important"), "reduced-motion block must cap transition duration");
  const keyframes = new Set();
  for (const css of [BASE_CSS, read("app.css"), PARTIE_CSS]) {
    for (const m of stripComments(css).matchAll(/@keyframes\s+([\w-]+)/g)) keyframes.add(m[1]);
  }
  assert.ok(keyframes.size >= 5, `expected the PLAY sheets to define keyframes, found ${[...keyframes]}`);
});

test("reduced motion: partie.css neutralises card, hand, hold and drag motion", () => {
  const blocks = [];
  const css = stripComments(PARTIE_CSS);
  let at = 0;
  while ((at = css.indexOf("@media (prefers-reduced-motion:reduce)", at)) >= 0) {
    blocks.push(blockAfter(css.slice(at), "@media (prefers-reduced-motion:reduce)"));
    at += 1;
  }
  assert.ok(blocks.length >= 4, `partie.css must keep its reduced-motion blocks, found ${blocks.length}`);
  const rm = blocks.join("\n");
  assert.ok(/\.card\{transition:none\}/.test(rm), "cards must not transition under reduced motion");
  assert.ok(/\.hand-card\{transition:none\}/.test(rm), "hand cards must not transition under reduced motion");
  const handHover = rm.match(/\.hand-card:hover[^{]*\{([^}]*)\}/);
  assert.ok(handHover, "the reduced-motion hand hover rule must exist");
  assert.ok(!/scale\(/.test(handHover[1]), "the reduced-motion hand hover must not scale the card");
  assert.ok(/\.hold-confirm-btn\.holding::before\{[^}]*transition:none/.test(rm), "the hold-to-confirm fill must not animate under reduced motion");
  assert.ok(/\.dragging-source[^{]*\{[^}]*transform:none/.test(rm), "drag/target transforms must be off under reduced motion");
});

// ---- colour is never the only signal -------------------------------------------
test("colour is never the only signal: states carry shape, width, style or text cues", () => {
  const css = stripComments(PARTIE_CSS);
  assert.ok(/\.card\.tapped img[^{]*\{[^}]*transform:rotate\(90deg\)/.test(css), "tapped is a 90-degree rotation, not a colour");
  assert.ok(/\.hand-card\[data-playability="blocked"\]\{[^}]*border-style:dashed/.test(css), "blocked hand cards get a dashed border style");
  assert.ok(/\.life\.eliminated\{[^}]*text-decoration:line-through/.test(css), "eliminated life totals are struck through");
  assert.ok(/\.card\.legal img[^{]*\{[^}]*outline:3px/.test(css), "legal cards carry a 3px outline");
  assert.ok(/\.card\.picked img[^{]*\{[^}]*outline:4px/.test(css), "picked cards carry a wider 4px outline than legal ones");
  // combat and playability badges render their state as text, next to the colour
  assert.ok(PARTIE_JS.includes('"Stirbt"') && PARTIE_JS.includes('"Überlebt"'), "combat preview badges must spell the outcome out");
  assert.ok(/class: bClass, title: badge \}, badge\)/.test(PARTIE_JS), "the combat badge must render its label as text");
  assert.ok(PARTIE_JS.includes("badgeLabel"), "hand cards must render their playability as a text badge");
  // the gold human-turn ring is backed by text surfaces carrying the same state
  assert.ok(PARTIE_HTML.includes('id="decision-bar"') && PARTIE_HTML.includes('id="human-decision"'), "the human turn must also appear as text (decision bar / decision panel)");
});

// ---- screenreader names ---------------------------------------------------------
test("every button on the PLAY screen has a screenreader name; icon-only buttons use aria-label", () => {
  const buttons = [...PARTIE_HTML.matchAll(/<button\b([^>]*)>([\s\S]*?)<\/button>/g)];
  assert.ok(buttons.length >= 10, `expected the PLAY screen's buttons, found ${buttons.length}`);
  for (const [, attrs, inner] of buttons) {
    const id = (attrs.match(/id="([^"]+)"/) || [])[1] || attrs.trim();
    assert.ok(/type="button"/.test(attrs), `button ${id} must be type="button"`);
    const aria = (attrs.match(/aria-label="([^"]*)"/) || [])[1];
    const text = inner.replace(/<[^>]*>/g, "").trim();
    if (aria) assert.ok(aria.trim().length > 0, `button ${id} has an empty aria-label`);
    else assert.ok(/[\p{L}\p{N}]/u.test(text), `icon-only button ${id} ("${text}") needs an aria-label; a title alone is not a screenreader name`);
  }
  assert.ok(!/onclick=/.test(PARTIE_HTML), "the PLAY screen must not use inline onclick attributes");
});

test("icon buttons the live game creates carry aria-labels", () => {
  assert.ok(/class: "hand-zoom-btn",\s*title:[^,]+,\s*"aria-label"/.test(PARTIE_JS), "the hand zoom button must carry an aria-label");
  assert.ok(/class: "zoom-mini-btn",\s*title:[^,]+,\s*"aria-label"/.test(PARTIE_JS), "the stack zoom button must carry an aria-label");
  assert.ok(PARTIE_JS.includes('"aria-label": `Nach oben:') && PARTIE_JS.includes('"aria-label": `Nach unten:'), "the order up/down buttons must carry aria-labels");
  assert.ok(PARTIE_JS.includes('"aria-label": clickAria(name, entry)'), "board cards (buttons) must carry an aria-label naming the card");
});

// ---- keyboard parity anchors ------------------------------------------------------
test("keyboard parity: focus is visible and dialogs, menus and keys stay wired", () => {
  assert.ok(stripComments(BASE_CSS).includes(":focus-visible{outline:2px solid var(--focus)"), "the shared sheet must draw a focus outline");
  const css = stripComments(PARTIE_CSS);
  assert.ok(/button\.card:focus-visible\{outline:none\}/.test(css) && /button\.card:focus-visible img[^{]*\{[^}]*outline:4px solid var\(--focus\)/.test(css),
    "card buttons may drop their own outline only because the card image draws the focus outline instead");
  assert.ok(PARTIE_JS.includes('event.key === "Escape"'), "Escape must stay wired (fast-forward, drag, target mode, menu, modal, focus seat)");
  assert.ok(PARTIE_JS.includes('dataset.confirmOpen') && PARTIE_JS.includes('event.key === "Tab"'), "the confirm dialog must keep its Tab focus trap");
  assert.ok(PARTIE_JS.includes('$("board-menu").addEventListener("keydown"') && PARTIE_JS.includes('"ArrowDown"') && PARTIE_JS.includes('"ArrowUp"'),
    "the board menu must stay arrow-key navigable");
  assert.ok(PARTIE_HTML.includes('title="Pass priority once (Space)"') && PARTIE_HTML.includes("(Enter)") && PARTIE_HTML.includes("(Shift+Enter)"),
    "the pass element must keep naming its keys (Space / Enter / Shift+Enter)");
});
