"""The pages around the table share a safe, persistent display preference."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_locale_loader_scope_and_order() -> None:
    marker = '<script src="workspace_locale.js"></script>'
    for route in ("spielen.html", "freunde.html", "simulieren.html", "vergleich.html"):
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
