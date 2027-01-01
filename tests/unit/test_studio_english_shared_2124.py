"""Number and label wording of the shared helpers follows the page language."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_workspace_english_interprets_shared_copy_without_changing_other_views() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const dir = process.argv[1];
globalThis.document = { documentElement: { lang: "en", dataset: {} }, addEventListener() {} };
globalThis.location = { pathname: "/vergleich.html" };
const load = (file, name) => new Function(fs.readFileSync(path.join(dir, file), "utf8") + ";return " + name)();
globalThis.StudioUI = load("ui.js", "StudioUI");
const labels = {};
for (const pathname of ["/simulieren.html", "/vergleich.html"]) {
  globalThis.location.pathname = pathname;
  assert.equal(StudioUI.num(1234.5, 1), "1,234.5");
  assert.equal(StudioUI.pct(0.125), "12.5%");
  labels[pathname] = StudioUI.num(null);
}
globalThis.location.pathname = "/partie.html";
assert.equal(StudioUI.num(1234.5, 1), "1.234,5");
globalThis.location.pathname = "/vergleich.html";
// SIMULATE follows the page language like every other view
globalThis.document.documentElement.dataset.studioPane = "simulate";
assert.equal(StudioUI.num(1234.5, 1), "1,234.5");
assert.equal(StudioUI.num(null), "unknown");
assert.equal(StudioUI.mapFailureReason("BRIDGE_TIMEOUT"), "engine time limit");
globalThis.document.documentElement.lang = "de";
assert.equal(StudioUI.num(1234.5, 1), "1.234,5");
assert.equal(StudioUI.num(null), "unbekannt");
assert.equal(StudioUI.mapFailureReason("BRIDGE_TIMEOUT"), "Engine-Zeitlimit");
globalThis.document.documentElement.lang = "en";
globalThis.document.documentElement.dataset.studioPane = "build";
assert.equal(StudioUI.num(1234.5, 1), "1,234.5");
assert.equal(StudioUI.mapFailureReason("BRIDGE_TIMEOUT"), "engine time limit");
globalThis.document.documentElement.lang = "de";
labels.germanDocument = StudioUI.num(null);
console.log(JSON.stringify(labels));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC)], check=True, capture_output=True, text=True
    )
    assert json.loads(done.stdout) == {
        "/simulieren.html": "unknown",
        "/vergleich.html": "unknown",
        "germanDocument": "unbekannt",
    }
