"""The game page shows a card's name until its picture has arrived (partie.js, ``namedImage``)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"

_SCRIPT = """
const state = { noImage: new Set(), shownImage: new Set() };
function h(tag, props, ...kids) {
  const node = { tag, props: props || {}, text: kids.join(""), on: {}, now: null };
  node.now = node;
  node.addEventListener = (kind, act) => { node.on[kind] = act; };
  node.replaceWith = (other) => { node.now = other; };
  return node;
}
let made = [];
const plain = h; h = (...args) => { const node = plain(...args); made.push(node); return node; };
%s
const out = {};
const first = cardFace("Sol Ring"), picture = made.find((node) => node.tag === "img");
out.loading = [first.now.tag, first.now.text];
picture.on.load(); out.loaded = first.now.tag;
out.again = cardFace("Sol Ring").tag;
made = []; const lost = cardFace("Nowhere"); made.find((node) => node.tag === "img").on.error();
out.failed = [lost.now.tag, lost.now.text];
out.failedAgain = [cardFace("Nowhere").tag, made.filter((node) => node.tag === "img").length];
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_card_shows_its_name_until_the_picture_is_there() -> None:
    js = (STATIC / "partie.js").read_text("utf-8")
    source = js[
        js.index("function cardFace(name, art = false) {") : js.index("function fillCardMetaNodes(")
    ]
    run = subprocess.run(
        ["node", "-e", _SCRIPT % source], capture_output=True, text=True, check=True
    )
    assert json.loads(run.stdout) == {
        "loading": ["div", "Sol Ring"],
        "loaded": "img",
        "again": "img",
        "failed": ["div", "Nowhere"],
        "failedAgain": ["div", 1],
    }
