"""The four workspace entry points share a safe, persistent display preference."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_locale_loader_scope_and_order() -> None:
    marker = '<script src="workspace_locale.js"></script>'
    for route in ("index.html", "decks.html", "tierliste.html", "daten.html"):
        source = (STATIC / route).read_text(encoding="utf-8")
        assert source.count(marker) == 1
        assert source.index(marker) < source.index('<script src="ui.js"></script>')
        assert '<html lang="en">' in source
    assert marker not in (STATIC / "partie.html").read_text(encoding="utf-8")


def test_language_choice_reloads_only_after_validation_and_storage() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const path = process.argv[1];
const code = require("node:fs").readFileSync(path, "utf8");
const init = new Function("document", "localStorage", "location", "CustomEvent", code + ";return StudioLocale;");
function evaluate(saved, {blocked = false, unreadable = false, unwritable = false} = {}) {
  const events = [], writes = [], changes = [];
  const doc = {documentElement: {}, addEventListener() {}, dispatchEvent(event) {
    events.push([event.type, event.cancelable]); return !blocked;
  }};
  const storage = {
    getItem() {if (unreadable) throw Error("unavailable"); return saved;},
    setItem(key, value) {if (unwritable) throw Error("unavailable"); writes.push([key, value]);}
  };
  const nav = {reload() {changes.push("reload");}};
  const locale = init(doc, storage, nav, class {
    constructor(type, opts) {this.type = type; this.cancelable = opts.cancelable;}
  });
  return {locale, doc, events, writes, changes};
}
const picks = [evaluate(null), evaluate("fr"), evaluate("de"), evaluate("de", {unreadable: true})];
const good = picks[0];
good.locale.selectLanguage("fr");
good.locale.selectLanguage("en");
good.locale.selectLanguage("de");
const blocked = evaluate("de", {blocked: true});
const blockedMessage = blocked.locale.selectLanguage("en");
const unavailable = evaluate(null, {unwritable: true});
const storageMessage = unavailable.locale.selectLanguage("de");
console.log(JSON.stringify({
  languages: picks.map(({doc, locale}) => [doc.documentElement.lang, locale.text("English", "Deutsch")]),
  good: [good.events, good.writes, good.changes],
  blocked: [blockedMessage, blocked.writes, blocked.changes],
  storage: [storageMessage, unavailable.writes, unavailable.changes],
}));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC / "workspace_locale.js")],
        check=True,
        text=True,
        capture_output=True,
    )
    out = json.loads(done.stdout)
    assert out["languages"] == [
        ["en", "English"],
        ["en", "English"],
        ["de", "Deutsch"],
        ["en", "English"],
    ]
    assert out["good"] == [
        [["studio-workspace-language-change", True]],
        [["studio.workspace.language", "de"]],
        ["reload"],
    ]
    assert out["blocked"] == [
        "Speichere oder schließe die aktuelle Bearbeitung, bevor du die Sprache wechselst.",
        [],
        [],
    ]
    assert out["storage"] == ["Could not save your language preference in this browser.", [], []]


def test_import_explanation_localizes_the_reason_not_the_original_input() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const code = require("node:fs").readFileSync(process.argv[1], "utf8");
const start = code.indexOf("function importIssueReason");
const end = code.indexOf(String.fromCharCode(10) + "}", start) + 2;
const inputs = ["leerer Kartenname", "Format nicht erkannt", "zu lang (über 80 Zeichen)",
  "ungültige Anzahl (erlaubt: 1 bis 999)", "Neue Rückmeldung"];
const render = (english) => {
  const read = new Function("buildCopy", code.slice(start, end) + ";return importIssueReason;")(
    (en, de) => english ? en : de);
  return inputs.map(read);
};
console.log(JSON.stringify([render(true), render(false)]));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC / "app.js")],
        check=True,
        text=True,
        capture_output=True,
    )
    english, german = json.loads(done.stdout)
    assert english == [
        "empty card name",
        "unrecognized format",
        "too long (over 80 characters)",
        "invalid quantity (allowed: 1 to 999)",
        "Neue Rückmeldung",
    ]
    assert german == [
        "leerer Kartenname",
        "Format nicht erkannt",
        "zu lang (über 80 Zeichen)",
        "ungültige Anzahl (erlaubt: 1 bis 999)",
        "Neue Rückmeldung",
    ]


def test_language_switch_preserves_unsaved_primer_and_plain_modal() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const path = process.argv[1];
const code = require("node:fs").readFileSync(path, "utf8");
const first = code.indexOf("function hasUncommittedWorkspaceEdit");
const last = code.indexOf(String.fromCharCode(10) + "start();", first);
function canSwitch(state, modal, primer, branchLoading = 0, committing = false) {
  let veto = false;
  const nodes = {modal, "primer-editor": primer};
  const document = {addEventListener(type, cb) {
    if (type !== "studio-workspace-language-change") throw Error(type);
    cb({preventDefault() {veto = true;}});
  }};
  new Function("StudioLocale", "document", "$", "state", "branchLoading", "committing",
    code.slice(first, last))({}, document, key => nodes[key], state, branchLoading, committing);
  return !veto;
}
const current = {primerText: "One" + String.fromCharCode(13, 10) + "Two"};
console.log(JSON.stringify([
  canSwitch(current, {hidden: true}, {value: "working text"}),
  canSwitch(current, {hidden: false}, null),
  canSwitch(current, {hidden: true}, {value: "One" + String.fromCharCode(10) + "Two"}),
  canSwitch({dirty:true}, {hidden:true}, null),
  canSwitch(current, {hidden:true}, null, 2),
  canSwitch(current, {hidden:true}, null, 0, true),
  canSwitch(current, null, null),
]));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC / "app.js")],
        check=True,
        text=True,
        capture_output=True,
    )
    assert json.loads(done.stdout) == [False, False, True, False, False, False, True]


def test_card_trend_uses_workspace_numbers_even_beside_simulate() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const fs = require("node:fs");
const path = require("node:path");
globalThis.document = {documentElement: {lang: "en", dataset: {studioPane: "simulate"}}, addEventListener() {}};
globalThis.location = {pathname: "/index.html"};
globalThis.StudioUI = new Function(fs.readFileSync(path.join(process.argv[1], "ui.js"), "utf8") + ";return StudioUI")();
const trend = new Function(fs.readFileSync(path.join(process.argv[1], "cardtrend.js"), "utf8") + ";return cardTrendPp")();
const shown = () => [StudioUI.num(12.5, 1), trend(0.125), StudioUI.num(12.5, 1)];
const english = shown();
document.documentElement.lang = "de";
console.log(JSON.stringify([english, shown()]));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC)],
        check=True,
        text=True,
        capture_output=True,
    )
    # SIMULATE beside it follows the page language too
    assert json.loads(done.stdout) == [["12.5", "+12.5 pp", "12.5"], ["12,5", "+12,5 pp", "12,5"]]


def test_language_veto_waits_for_all_accepted_tier_draft_edits() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path");
const tier = fs.readFileSync(path.join(process.argv[1], "tierliste.js"), "utf8");
const localeSource = fs.readFileSync(path.join(process.argv[1], "workspace_locale.js"), "utf8");
const queue = tier.slice(tier.indexOf("let deckQueue"), tier.indexOf('// "+ Deck" only'));
const guard = tier.slice(tier.indexOf("function canChangeTierLanguage"),
  tier.indexOf("// A failed front", tier.indexOf("function canChangeTierLanguage")));
assert.match(tier, /async function init[(][)] [{]\s+installTierLanguageGuard[(][)];/);
const during = {
  en: "Wait for the deck edits to finish, then change language again.",
  de: "Warte, bis die Deckänderungen abgeschlossen sind, und wechsle dann erneut die Sprache.",
};
const unsaved = {
  en: "Save or close the current edit before changing language.",
  de: "Speichere oder schließe die aktuelle Bearbeitung, bevor du die Sprache wechselst.",
};
const tick = () => new Promise(resolve => setImmediate(resolve));
async function exercise(language, firstFails) {
  const handlers = new Map(), writes = [], reloads = [], attempted = [], persisted = [], pending = [];
  const document = {documentElement: {}, addEventListener(type, cb) {handlers.set(type, cb);},
    dispatchEvent(evt) {handlers.get(evt.type)?.(evt); return !evt.defaultPrevented;}};
  const CustomEvent = class {
    constructor(type, opts) {this.type = type; Object.assign(this, opts);}
    preventDefault() {this.defaultPrevented = true;}
  };
  const locale = new Function("document", "localStorage", "location", "CustomEvent",
    localeSource + "\nreturn StudioLocale;"
  )(document, { getItem: () => language, setItem: (...args) => writes.push(args) },
    { reload: () => reloads.push(true) }, CustomEvent);
  const state = {
    deckLoaded: true, deckLoadTicket: 10, universe: {formEdited: false},
    strength: {draft: {fields: {}, name: "saved"}, selectedProfile: "saved"},
  };
  const select = {"deck-select": {value:"deck"}, "branch-select": {value:"main"}};
  const save = (card, delta, deck, branch) => {
    const mutation = [card.card_id, delta, deck, branch];
    attempted.push(mutation);
    return new Promise((resolve, reject) => pending.push({
      resolve() {persisted.push(mutation); resolve();}, reject,
    }));
  };
  const controller = new Function("document", "$", "state", "changeDeckNow", "tierCopy",
    queue + guard + "\ninstallTierLanguageGuard(); return {changeDeck, canChangeTierLanguage};"
  )(document, key => select[key], state, save, locale.text);
  await controller.changeDeck({card_id:"stale"}, -1, 9);
  assert.equal(controller.canChangeTierLanguage(), true, "stale card handler never queued");
  assert.deepEqual(attempted, []);

  const next = language === "en" ? "de" : "en";
  const first = controller.changeDeck({card_id:"A"}, -1);
  const firstResult = first.then(() => "saved", err => err.message);
  select["branch-select"].value = "side";
  const second = controller.changeDeck({card_id:"B"}, -1);
  assert.equal(locale.selectLanguage(next), during[language], "blocked synchronously at enqueue");
  await tick();
  assert.deepEqual(attempted, [["A", -1, "deck", "main"]]);
  assert.equal(locale.selectLanguage(next), during[language], "blocked during first request");

  if (firstFails) pending[0].reject(new Error("synthetic write failure"));
  else pending[0].resolve();
  assert.equal(await firstResult, firstFails ? "synthetic write failure" : "saved");
  await tick();
  assert.deepEqual(attempted, [["A", -1, "deck", "main"], ["B", -1, "deck", "side"]]);
  assert.equal(locale.selectLanguage(next), during[language], "blocked until second request finishes");
  assert.deepEqual([writes, reloads], [[], []], "blocked attempts never persist or reload");
  assert.equal(document.documentElement.lang, language);

  pending[1].resolve();
  await second;
  assert.deepEqual(persisted, firstFails ? attempted.slice(1) : attempted);
  state.universe.formEdited = true;
  assert.equal(locale.selectLanguage(next), unsaved[language], "still protect edited Universe");
  state.universe.formEdited = false;
  select["strength-panel"] = {classList: {contains: (key) => key === "working"}};
  assert.equal(locale.selectLanguage(next), unsaved[language], "wait for counted data refresh");
  delete select["strength-panel"];
  assert.equal(locale.selectLanguage(next), null, "retry can reload after queue drains");
  assert.deepEqual([writes, reloads], [[["studio.workspace.language", next]], [true]]);
}
(async () => {
  await exercise("en", false);
  await exercise("de", true);
})().catch(err => {console.error(err); process.exitCode = 1;});
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC)],
        check=False,
        text=True,
        capture_output=True,
    )
    assert done.returncode == 0, done.stderr
