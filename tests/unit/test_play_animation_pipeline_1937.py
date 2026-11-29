"""Unit tests and static/authority checks for #1937 (MP-12): the decoupled, non-blocking
animation pipeline for PLAY (static/motion.js, StudioMotion).

The pipeline is cosmetic only: the state DOM renders every snapshot immediately, animations
replay card movement afterwards via WAAPI (transform/opacity only), a click finishes them,
layers are promoted dynamically under the 20-layer cap, and the speed levels are exactly
1x / 2x / Instant. Nothing here may touch game state, legality or the server-side AI delay.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"
MOTION_JS = STATIC_DIR / "motion.js"
PARTIE_JS = STATIC_DIR / "partie.js"
PARTIE_HTML = STATIC_DIR / "partie.html"
PARTIE_CSS = STATIC_DIR / "partie.css"


def _run_node(script: str) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    src = "\n".join([MOTION_JS.read_text(encoding="utf-8"), script])
    proc = subprocess.run([node, "-e", src], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else {}


def test_motion_node_test_file_runs() -> None:
    """Runs tests/js/motion.test.mjs (node:test). No node: skipped, which is NOT_RUN, not a pass."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed, tests/js/motion.test.mjs did not run")
    result = subprocess.run(
        [
            node,
            "--test",
            "--test-reporter=tap",
            str(REPO_ROOT / "tests" / "js" / "motion.test.mjs"),
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "# fail 0" in result.stdout and "# pass 0" not in result.stdout


def test_adapter_flip_enter_cap_and_finish_all() -> None:
    """The DOM adapter replays exactly the snapshot's movement: moved cards FLIP from their old
    position, new cards crossfade in, unmoved cards stay still; promotion stops at 20 layers;
    finishAll lands every animation at its final state and restores styles and budget."""
    data = _run_node(
        """
function fakeEl(id, x, y) {
  return {
    dataset: { objectId: id },
    style: {},
    _x: x, _y: y,
    animations: [],
    getBoundingClientRect() { return { left: this._x, top: this._y }; },
    animate(keyframes, timing) {
      const a = { keyframes, timing, finished: false,
        finish() { this.finished = true; if (this.onfinish) this.onfinish(); },
        cancel() { if (this.oncancel) this.oncancel(); } };
      this.animations.push(a);
      return a;
    }
  };
}
const root = (els) => ({ querySelectorAll: () => els });

const beforeRoot = root([fakeEl("a", 0, 0), fakeEl("b", 100, 0)]);
const before = StudioMotion.captureRects(beforeRoot);
const a2 = fakeEl("a", 0, 50), b2 = fakeEl("b", 100, 0), c2 = fakeEl("c", 200, 0);
const started = StudioMotion.playSnapshot(root([a2, b2, c2]), before, { speedId: "1x", reducedMotion: false });
const out = {
  started,
  aAnimations: a2.animations.length,
  aFrom: a2.animations.length ? a2.animations[0].keyframes[0].transform : null,
  aDuration: a2.animations.length ? a2.animations[0].timing.duration : null,
  bAnimations: b2.animations.length,
  cAnimations: c2.animations.length,
  cDuration: c2.animations.length ? c2.animations[0].timing.duration : null,
  promotedDuring: StudioMotion.promotedCount(),
  activeDuring: StudioMotion.activeCount(),
  aWillChange: a2.style.willChange,
  aTransition: a2.style.transition,
};
StudioMotion.finishAll();
out.aFinished = a2.animations[0].finished;
out.cFinished = c2.animations[0].finished;
out.promotedAfterFinish = StudioMotion.promotedCount();
out.activeAfterFinish = StudioMotion.activeCount();
out.aWillChangeRestored = a2.style.willChange;
out.aTransitionRestored = a2.style.transition;

// Layer cap: 25 moved cards all animate, but only 20 are promoted.
const many = [];
const manyBefore = new Map();
for (let i = 0; i < 25; i++) { many.push(fakeEl("m" + i, i * 10, 100)); manyBefore.set("m" + i, { x: i * 10, y: 0 }); }
out.capStarted = StudioMotion.playSnapshot(root(many), manyBefore, { speedId: "1x", reducedMotion: false });
out.capPromoted = StudioMotion.promotedCount();
out.capLastWillChange = many[24].style.willChange || "";
StudioMotion.finishAll();
out.capPromotedAfter = StudioMotion.promotedCount();
console.log(JSON.stringify(out));
"""
    )
    assert data == {
        "started": 2,
        "aAnimations": 1,
        "aFrom": "translate(0px, -50px)",
        "aDuration": 200,
        "bAnimations": 0,
        "cAnimations": 1,
        "cDuration": 150,
        "promotedDuring": 2,
        "activeDuring": 2,
        "aWillChange": "transform",
        "aTransition": "none",
        "aFinished": True,
        "cFinished": True,
        "promotedAfterFinish": 0,
        "activeAfterFinish": 0,
        "aWillChangeRestored": "",
        "aTransitionRestored": "",
        "capStarted": 25,
        "capPromoted": 20,
        "capLastWillChange": "",
        "capPromotedAfter": 0,
    }


def test_adapter_desync_instant_reduced_motion_and_missing_waapi() -> None:
    """A new snapshot finishes the previous snapshot's animations first (cosmetics never lag
    behind the engine state); Instant starts nothing; reduced motion never moves a card (only
    the enter crossfade remains); an element without WAAPI is skipped without an error."""
    data = _run_node(
        """
function fakeEl(id, x, y, withAnimate = true) {
  const el = {
    dataset: { objectId: id },
    style: {},
    _x: x, _y: y,
    animations: [],
    getBoundingClientRect() { return { left: this._x, top: this._y }; },
  };
  if (withAnimate) el.animate = function (keyframes, timing) {
    const a = { keyframes, timing, finished: false,
      finish() { this.finished = true; if (this.onfinish) this.onfinish(); },
      cancel() { if (this.oncancel) this.oncancel(); } };
    this.animations.push(a);
    return a;
  };
  return el;
}
const root = (els) => ({ querySelectorAll: () => els });
const out = {};

// Desync guard: first snapshot starts an animation, the second finishes it synchronously.
const first = fakeEl("a", 0, 100);
StudioMotion.playSnapshot(root([first]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: false });
const second = fakeEl("a", 0, 200);
StudioMotion.playSnapshot(root([second]), new Map([["a", { x: 0, y: 100 }]]), { speedId: "1x", reducedMotion: false });
out.firstFinishedBySecond = first.animations[0].finished;
out.secondStarted = second.animations.length;
StudioMotion.finishAll();

// Instant: nothing starts.
const inst = fakeEl("a", 0, 100);
out.instantStarted = StudioMotion.playSnapshot(root([inst]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "instant", reducedMotion: false });

// Reduced motion: the moved card does not animate; the new card only crossfades.
const rmMoved = fakeEl("a", 0, 100), rmNew = fakeEl("n", 50, 0);
out.rmStarted = StudioMotion.playSnapshot(root([rmMoved, rmNew]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: true });
out.rmMovedAnimations = rmMoved.animations.length;
out.rmNewAnimations = rmNew.animations.length;
out.rmNewDuration = rmNew.animations.length ? rmNew.animations[0].timing.duration : null;
out.rmNewKeyframes = rmNew.animations.length ? Object.keys(rmNew.animations[0].keyframes[0]) : null;
StudioMotion.finishAll();

// No WAAPI: skipped silently, budget untouched.
const plain = fakeEl("a", 0, 100, false);
out.plainStarted = StudioMotion.playSnapshot(root([plain]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: false });
out.promotedAtEnd = StudioMotion.promotedCount();
console.log(JSON.stringify(out));
"""
    )
    assert data == {
        "firstFinishedBySecond": True,
        "secondStarted": 1,
        "instantStarted": 0,
        "rmStarted": 1,
        "rmMovedAnimations": 0,
        "rmNewAnimations": 1,
        "rmNewDuration": 150,
        "rmNewKeyframes": ["opacity"],
        "plainStarted": 0,
        "promotedAtEnd": 0,
    }


def test_static_wiring_and_guardrails() -> None:
    """partie.html loads motion.js before partie.js and carries the Animation select; partie.js
    hooks capture/play/finish into renderView and start(); no static will-change anywhere
    (do-not-build #13); the module never reaches for the network or game state."""
    html = PARTIE_HTML.read_text(encoding="utf-8")
    partie = PARTIE_JS.read_text(encoding="utf-8")
    motion = MOTION_JS.read_text(encoding="utf-8")
    css = PARTIE_CSS.read_text(encoding="utf-8")

    assert '<script src="motion.js"></script>' in html
    assert html.index("motion.js") < html.index("partie.js")
    assert 'id="motion-speed"' in html

    assert "StudioMotion.captureRects" in partie
    assert "StudioMotion.playSnapshot" in partie
    assert "StudioMotion.finishAll" in partie
    assert "StudioMotion.install" in partie
    # The server-side AI tempo stays exactly the three-step ai_delay control of #1662.
    assert 'const SPEEDS = [[0, "No pause"], [250, "250 ms"], [1000, "1 s"]];' in partie

    assert "will-change" not in css
    assert "prefers-reduced-motion: reduce" in motion
    assert "matchMedia" in motion
    # Cosmetic layer only: no network, no legality, no decision surface.
    for forbidden in ("fetch(", "api(", "legal_options", "XMLHttpRequest"):
        assert forbidden not in motion
