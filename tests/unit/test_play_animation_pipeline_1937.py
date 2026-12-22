"""Unit tests and static/authority checks for #1937 (MP-12): the decoupled, non-blocking
animation pipeline for PLAY (static/motion.js, StudioMotion).

The pipeline is cosmetic only: the state DOM renders every snapshot immediately, animations
replay card movement afterwards via WAAPI (transform/opacity only), a click finishes them,
layers are promoted dynamically under the 20-layer cap, and the speed levels are exactly
1x / 2x / Instant. Nothing here may touch game state, legality or the server-side AI delay.
"""

from __future__ import annotations

import json
import os
import re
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


def _motion_source(mutation: tuple[str, str] | None = None) -> str:
    src = MOTION_JS.read_text(encoding="utf-8")
    if mutation is not None:
        old, new = mutation
        assert src.count(old) == 1, f"mutation anchor not unique in motion.js: {old!r}"
        src = src.replace(old, new)
    return src


def _run_node(script: str, mutation: tuple[str, str] | None = None) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    src = "\n".join([_motion_source(mutation), script])
    proc = subprocess.run([node, "-e", src], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else {}


# A fake board card: the clickable element ([data-object-id]) with visual children. WAAPI is
# faked on every element; an animation finishes only when finish() is called.
_FAKE_DOM = """
function fakeAnimate(owner) {
  return function (keyframes, timing) {
    const a = { keyframes, timing, finished: false,
      finish() { this.finished = true; if (this.onfinish) this.onfinish(); },
      cancel() { if (this.oncancel) this.oncancel(); } };
    owner.animations.push(a);
    return a;
  };
}
function fakeKid(withAnimate = true) {
  const kid = { style: {}, animations: [] };
  if (withAnimate) kid.animate = fakeAnimate(kid);
  return kid;
}
function fakeEl(id, x, y, opts = {}) {
  const el = {
    dataset: { objectId: id }, style: {}, _x: x, _y: y, animations: [],
    children: Array.from({ length: opts.kids === undefined ? 1 : opts.kids }, () => fakeKid(opts.animate !== false)),
    getBoundingClientRect() { return { left: this._x, top: this._y }; },
  };
  if (opts.animate !== false) el.animate = fakeAnimate(el);
  return el;
}
const root = (els) => ({ querySelectorAll: () => els });
const allAnimations = (el) => [...el.animations, ...el.children.flatMap((k) => k.animations)];
"""


def test_adapter_flip_enter_cap_and_finish_all() -> None:
    """The DOM adapter replays exactly the snapshot's movement: moved cards slide their visual
    children from the old position (the clickable card itself is never animated), new cards
    crossfade in, unmoved cards stay still; promotion stops at 20 layers; finishAll lands every
    animation at its final state and restores styles and budget."""
    data = _run_node(
        _FAKE_DOM
        + """
const beforeRoot = root([fakeEl("a", 0, 0), fakeEl("b", 100, 0)]);
const before = StudioMotion.captureRects(beforeRoot);
const a2 = fakeEl("a", 0, 50), b2 = fakeEl("b", 100, 0), c2 = fakeEl("c", 200, 0);
const started = StudioMotion.playSnapshot(root([a2, b2, c2]), before, { speedId: "1x", reducedMotion: false });
const aKid = a2.children[0];
const out = {
  started,
  aSelfAnimations: a2.animations.length,
  aKidAnimations: aKid.animations.length,
  aFrom: aKid.animations.length ? aKid.animations[0].keyframes[0].transform : null,
  aTimingKeys: aKid.animations.length ? Object.keys(aKid.animations[0].timing) : null,
  aDuration: aKid.animations.length ? aKid.animations[0].timing.duration : null,
  bAnimations: allAnimations(b2).length,
  cSelfAnimations: c2.animations.length,
  cDuration: c2.animations.length ? c2.animations[0].timing.duration : null,
  cTimingKeys: c2.animations.length ? Object.keys(c2.animations[0].timing) : null,
  promotedDuring: StudioMotion.promotedCount(),
  activeDuring: StudioMotion.activeCount(),
  cardWillChange: a2.style.willChange || "",
  kidWillChange: aKid.style.willChange,
  kidTransition: aKid.style.transition,
  kidPointerEvents: aKid.style.pointerEvents,
  cardPointerEvents: a2.style.pointerEvents || "",
};
StudioMotion.finishAll();
out.kidFinished = aKid.animations[0].finished;
out.cFinished = c2.animations[0].finished;
out.promotedAfterFinish = StudioMotion.promotedCount();
out.activeAfterFinish = StudioMotion.activeCount();
out.kidWillChangeRestored = aKid.style.willChange;
out.kidTransitionRestored = aKid.style.transition;
out.kidPointerEventsRestored = aKid.style.pointerEvents;

// Layer cap: 25 moved cards all animate, but only 20 are promoted.
const many = [];
const manyBefore = new Map();
for (let i = 0; i < 25; i++) { many.push(fakeEl("m" + i, i * 10, 100)); manyBefore.set("m" + i, { x: i * 10, y: 0 }); }
out.capStarted = StudioMotion.playSnapshot(root(many), manyBefore, { speedId: "1x", reducedMotion: false });
out.capPromoted = StudioMotion.promotedCount();
out.capLastWillChange = many[24].children[0].style.willChange || "";
out.capCardsNeverAnimated = many.every((m) => m.animations.length === 0);
StudioMotion.finishAll();
out.capPromotedAfter = StudioMotion.promotedCount();
console.log(JSON.stringify(out));
"""
    )
    assert data == {
        "started": 2,
        "aSelfAnimations": 0,  # V-01: the clickable element is never animated
        "aKidAnimations": 1,
        "aFrom": "translate(0px, -50px)",
        "aTimingKeys": ["duration", "easing"],  # no delay (V-06), no fill (static hit box)
        "aDuration": 200,
        "bAnimations": 0,
        "cSelfAnimations": 1,
        "cDuration": 150,
        "cTimingKeys": ["duration", "easing"],
        "promotedDuring": 2,
        "activeDuring": 2,
        "cardWillChange": "",
        "kidWillChange": "transform",
        "kidTransition": "none",
        "kidPointerEvents": "none",  # moving art is transparent to the pointer
        "cardPointerEvents": "",
        "kidFinished": True,
        "cFinished": True,
        "promotedAfterFinish": 0,
        "activeAfterFinish": 0,
        "kidWillChangeRestored": "",
        "kidTransitionRestored": "",
        "kidPointerEventsRestored": "",
        "capStarted": 25,
        "capPromoted": 20,
        "capLastWillChange": "",
        "capCardsNeverAnimated": True,
        "capPromotedAfter": 0,
    }


def test_a_move_keeps_the_resting_transform_of_the_visual_child() -> None:
    """A tapped card's art rests at rotate(90deg): the offset goes in front of it, so the
    rotation is kept for the whole move."""
    data = _run_node(
        _FAKE_DOM
        + """
const tapped = fakeEl("t", 0, 30);
globalThis.getComputedStyle = (el) => ({ transform: el === tapped.children[0] ? "matrix(0, 1, -1, 0, 0, 0)" : "none" });
StudioMotion.playSnapshot(root([tapped]), new Map([["t", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: false });
console.log(JSON.stringify(tapped.children[0].animations[0].keyframes));
"""
    )
    assert data == [
        {"transform": "translate(0px, -30px) matrix(0, 1, -1, 0, 0, 0)"},
        {"transform": "translate(0px, 0px) matrix(0, 1, -1, 0, 0, 0)"},
    ]


def test_first_render_and_unrelated_boards_animate_nothing() -> None:
    """P2: with an empty before-map (first render) or no card in common (another game) nothing
    moves and nothing fades in; a card new to an otherwise known board still crossfades in, with
    no delay."""
    data = _run_node(
        _FAKE_DOM
        + """
const out = {};
const one = () => [fakeEl("a", 0, 0), fakeEl("b", 50, 0)];
out.emptyBefore = StudioMotion.playSnapshot(root(one()), new Map(), { speedId: "1x", reducedMotion: false });
out.disjoint = StudioMotion.playSnapshot(root(one()), new Map([["x", { x: 1, y: 1 }]]), { speedId: "1x", reducedMotion: false });
const els = [fakeEl("a", 0, 0), fakeEl("n", 50, 0)];
out.overlapStarted = StudioMotion.playSnapshot(root(els), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: false });
out.enterDelay = els[1].animations[0].timing.delay === undefined;
console.log(JSON.stringify(out));
"""
    )
    assert data == {"emptyBefore": 0, "disjoint": 0, "overlapStarted": 1, "enterDelay": True}


def test_adapter_desync_instant_reduced_motion_and_missing_waapi() -> None:
    """A new snapshot finishes the previous snapshot's animations first (cosmetics never lag
    behind the engine state); Instant starts nothing; reduced motion never moves a card (only
    the enter crossfade remains); an element without WAAPI is skipped without an error."""
    data = _run_node(
        _FAKE_DOM
        + """
const out = {};
// Desync guard: first snapshot starts an animation, the second finishes it synchronously.
const first = fakeEl("a", 0, 100);
StudioMotion.playSnapshot(root([first]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: false });
const second = fakeEl("a", 0, 200);
StudioMotion.playSnapshot(root([second]), new Map([["a", { x: 0, y: 100 }]]), { speedId: "1x", reducedMotion: false });
out.firstFinishedBySecond = first.children[0].animations[0].finished;
out.secondStarted = second.children[0].animations.length;
StudioMotion.finishAll();

// Instant: nothing starts.
const inst = fakeEl("a", 0, 100);
out.instantStarted = StudioMotion.playSnapshot(root([inst]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "instant", reducedMotion: false });

// Reduced motion: the moved card does not animate; the new card only crossfades.
const rmMoved = fakeEl("a", 0, 100), rmNew = fakeEl("n", 50, 0);
out.rmStarted = StudioMotion.playSnapshot(root([rmMoved, rmNew]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: true });
out.rmMovedAnimations = allAnimations(rmMoved).length;
out.rmNewAnimations = rmNew.animations.length;
out.rmNewDuration = rmNew.animations.length ? rmNew.animations[0].timing.duration : null;
out.rmNewKeyframes = rmNew.animations.length ? Object.keys(rmNew.animations[0].keyframes[0]) : null;
StudioMotion.finishAll();

// No WAAPI: skipped silently, budget untouched.
const plain = fakeEl("a", 0, 100, { animate: false });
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


# The watchdog scenario: an animation that never finishes by itself. The fake timer records the
# delay motion.js asks for; firing it must clean every temporary effect state up.
_WATCHDOG_SCENARIO = (
    _FAKE_DOM
    + """
const timers = [];
globalThis.setTimeout = (fn, ms) => { const t = { fn, ms, cleared: false }; timers.push(t); return t; };
globalThis.clearTimeout = (t) => { if (t) t.cleared = true; };
const card = fakeEl("a", 0, 40);
const enterCard = fakeEl("n", 80, 0);
StudioMotion.playSnapshot(root([card, enterCard]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: false });
const kid = card.children[0];
const out = { delays: timers.map((t) => t.ms), activeBefore: StudioMotion.activeCount(), promotedBefore: StudioMotion.promotedCount() };
// the clock reaches 2.5 s: every timer due by then fires
for (const t of timers) if (t.ms <= 2500 && !t.cleared) t.fn();
out.activeAfter = StudioMotion.activeCount();
out.promotedAfter = StudioMotion.promotedCount();
out.kidFinishedByWatchdog = kid.animations[0].finished;
out.willChangeAfter = kid.style.willChange;
out.transitionAfter = kid.style.transition;
console.log(JSON.stringify(out));
"""
)


def _watchdog_ok(data: dict[str, object]) -> bool:
    return (
        data.get("delays") == [2500, 2500]
        and data.get("activeBefore") == 2
        and data.get("activeAfter") == 0
        and data.get("promotedAfter") == 0
        and data.get("kidFinishedByWatchdog") is True
        and data.get("willChangeAfter") == ""
        and data.get("transitionAfter") == ""
    )


def test_the_watchdog_cleans_up_a_stuck_animation_after_2500_ms() -> None:
    assert _watchdog_ok(_run_node(_WATCHDOG_SCENARIO))


@pytest.mark.parametrize(
    "mutation",
    [
        ("}, WATCHDOG_MS);", "}, WATCHDOG_MS * 100);"),
        ("const WATCHDOG_MS = 2500;", "const WATCHDOG_MS = 25000;"),
        ("entry.timer = setTimeout(() => {", "entry.timer = (() => {"),
    ],
    ids=["delay-scaled", "constant-raised", "never-armed"],
)
def test_mutant_watchdog_gap_is_caught(mutation: tuple[str, str]) -> None:
    """P2-c (i): the watchdog test fails when the watchdog is huge or never armed."""
    try:
        mutated = _run_node(_WATCHDOG_SCENARIO, mutation)
    except AssertionError:
        return  # a mutant that cannot even run is caught too
    assert not _watchdog_ok(mutated)


def test_mutant_without_finish_all_in_play_snapshot_is_caught() -> None:
    """P2-c (iii): playSnapshot must finish the previous snapshot's animations first."""
    script = (
        _FAKE_DOM
        + """
const first = fakeEl("a", 0, 100);
StudioMotion.playSnapshot(root([first]), new Map([["a", { x: 0, y: 0 }]]), { speedId: "1x", reducedMotion: false });
const second = fakeEl("a", 0, 200);
StudioMotion.playSnapshot(root([second]), new Map([["a", { x: 0, y: 100 }]]), { speedId: "1x", reducedMotion: false });
console.log(JSON.stringify({ firstFinishedBySecond: first.children[0].animations[0].finished }));
"""
    )
    assert _run_node(script) == {"firstFinishedBySecond": True}
    anchor = "  function playSnapshot(root, before, options = {}) {\n    finishAll();"
    mutated = _run_node(script, (anchor, "  function playSnapshot(root, before, options = {}) {"))
    assert mutated == {"firstFinishedBySecond": False}


def _will_change_assignments(src: str) -> list[str]:
    return [line.strip() for line in src.splitlines() if re.search(r"willChange\s*=(?!=)", line)]


def _will_change_guard_ok(src: str) -> bool:
    """will-change is set from JS only inside the layer-budget path (`if (promoted)`) or to put
    back what the element had before; never unconditionally, never anywhere else."""
    for line in _will_change_assignments(src):
        if line.startswith("if (promoted) "):
            continue
        if re.fullmatch(r"[\w.]+\.style\.willChange = entry\.prevWillChange;", line):
            continue
        return False
    return True


def test_will_change_is_set_only_inside_the_layer_budget_path() -> None:
    """P2-c (ii): the static guard scans motion.js for willChange assignments."""
    src = _motion_source()
    assert _will_change_assignments(src), "the dynamic promotion is expected to exist"
    assert _will_change_guard_ok(src)
    # mutants: a static promotion on every animated element, and a stray one next to it
    always = (
        'if (promoted) el.style.willChange = kind === "move" ? "transform" : "opacity";',
        'el.style.willChange = "transform";',
    )
    assert not _will_change_guard_ok(_motion_source(always))
    stray = (
        '    el.style.transition = "none";\n',
        '    el.style.transition = "none";\n    el.style.willChange = "transform";\n',
    )
    assert not _will_change_guard_ok(_motion_source(stray))
    # and nowhere else in the page: no style sheet and no other script sets it
    assert "will-change" not in PARTIE_CSS.read_text(encoding="utf-8")
    assert not _will_change_assignments(PARTIE_JS.read_text(encoding="utf-8"))


def test_pacing_and_fill_are_gone_from_the_motion_layer() -> None:
    """P2-b / P1: no stagger (DOM order is no engine sequence) and no `fill: backwards`."""
    src = _motion_source()
    for forbidden in ("pacingDelayMs", "PACING_", "fill:", "delay:"):
        assert forbidden not in src, forbidden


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
    # a missing motion.js is said out loud like the other table scripts
    assert 'noteMissingModule("motion.js")' in partie
    # The server-side AI tempo stays exactly the three-step ai_delay control of #1662.
    assert 'const SPEEDS = [[0, "No pause"], [250, "250 ms"], [1000, "1 s"]];' in partie

    assert "will-change" not in css
    assert "prefers-reduced-motion: reduce" in motion
    assert "matchMedia" in motion
    # Cosmetic layer only: no network, no legality, no decision surface.
    for forbidden in ("fetch(", "api(", "legal_options", "XMLHttpRequest"):
        assert forbidden not in motion


# ---- browser tests (real Chromium through Playwright), #1937 follow-up -----------------------
# The clickable board card keeps its final hit box while its art animates (#1977 V-01), so clicks
# during a flight are never lost. They need Node, the `playwright` package and a Chromium build;
# without them each test is skipped as NOT_RUN (never a pass). The page is the real partie.html
# with a synthetic game (tests/js/browser/scenario.js, no engine, no network);
# tests/js/browser/motion_hitbox.js drives it and prints one JSON line.

BROWSER_DIR = REPO_ROOT / "tests" / "js" / "browser"


def _node_path() -> str:
    parts = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    for candidate in (
        "/usr/local/lib/node_modules_global",
        "/usr/lib/node_modules",
        "/usr/local/lib/node_modules",
    ):
        if Path(candidate, "playwright").is_dir():
            parts.append(candidate)
    return os.pathsep.join(parts)


def _drive(static_dir: Path, script: str = "motion_hitbox.js") -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    env = {**os.environ, "NODE_PATH": _node_path()}
    probe = subprocess.run(
        [node, "-e", "require('playwright')"], capture_output=True, text=True, env=env, check=False
    )
    if probe.returncode != 0:
        pytest.skip("NOT_RUN: the playwright package is not installed")
    done = subprocess.run(
        [node, str(BROWSER_DIR / script), str(static_dir)],
        capture_output=True,
        text=True,
        env=env,
        cwd=BROWSER_DIR,
        timeout=180,
        check=False,
    )
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    result = json.loads(lines[-1]) if lines else {}
    if "error" in result and "xecutable" in str(result["error"]):
        pytest.skip("NOT_RUN: no Chromium build for Playwright")
    assert done.returncode == 0 and "error" not in result, done.stdout + done.stderr
    return result


@pytest.fixture(scope="module")
def page_run() -> dict[str, object]:
    return _drive(STATIC_DIR)


def test_five_fast_clicks_during_a_flight_are_all_received(page_run: dict[str, object]) -> None:
    assert page_run["flightAnimations"] >= 30  # a frame update animating 30+ pieces of art
    assert page_run["animatingAtStart"] > 0
    assert page_run["picks"] == 5
    assert page_run["fiveClicksMs"] < 1000
    assert page_run["fiveReceived"] == 5
    assert page_run["lateClickLanded"] is True  # one more click, 700 ms later, on the last tile


def test_the_clickable_card_is_never_animated_and_stays_put(page_run: dict[str, object]) -> None:
    assert page_run["cardOffsetMidFlight"] == 0
    assert page_run["animatedTargetsAreCards"] == 0


def test_first_render_animates_and_fades_nothing(page_run: dict[str, object]) -> None:
    assert page_run["firstRender"] == {"animations": 0, "faded": 0}


def test_a_drag_starts_while_the_table_animates(page_run: dict[str, object]) -> None:
    drag = page_run["drag"]
    assert isinstance(drag, dict)
    assert drag["startedWhileAnimating"] is True and drag["active"] is True
    assert drag["source"] == "hand-5"


def test_watchdog_and_reduced_motion_in_the_browser(page_run: dict[str, object]) -> None:
    assert page_run["watchdog"] == {"active": 0, "promoted": 0, "running": 0, "strayWillChange": 0}
    assert page_run["reduced"] == {"moveAnimations": 0}


def test_a_missing_motion_script_is_said_out_loud_and_the_board_still_draws(
    page_run: dict[str, object],
) -> None:
    missing = page_run["missing"]
    assert isinstance(missing, dict)
    assert missing["tiles"] > 0 and missing["selectDisabled"] is True
    assert "motion.js" in missing["toast"]


def _mutant_static(tmp_path: Path, old: str, new: str) -> Path:
    dest = tmp_path / "static"
    shutil.copytree(STATIC_DIR, dest)
    motion = dest / "motion.js"
    src = motion.read_text(encoding="utf-8")
    assert src.count(old) == 1, old
    motion.write_text(src.replace(old, new), encoding="utf-8")
    return dest


def test_mutant_animating_the_card_itself_is_caught(tmp_path: Path) -> None:
    """The old design: the clickable card is the animated element, held at the old place with
    fill backwards and a stagger. The browser test must fail on it."""
    mutant = _mutant_static(
        tmp_path,
        "? startMove(target.el, item, duration)",
        '? startOne(target.el, moveKeyframes(item.dx, item.dy), { duration, easing: EASING, delay: 400, fill: "backwards" }, "move")',
    )
    run = _drive(mutant)
    assert (
        run["animatedTargetsAreCards"] > 0
        or run["cardOffsetMidFlight"] > 0
        or run["fiveReceived"] < 5
    )


def test_mutant_art_that_catches_the_pointer_is_caught(tmp_path: Path) -> None:
    mutant = _mutant_static(
        tmp_path, 'if (kind === "move") el.style.pointerEvents = "none";', "void 0;"
    )
    run = _drive(mutant)
    assert run["fiveReceived"] < 5


# ---- group badge grammar in the browser (#1938): a x12 group of identical tokens -------------
# tests/js/browser/group_badge.js drives the real page; the mock server replays engine-shaped
# decisions and records every answer the page posts (the mock decides nothing).


@pytest.fixture(scope="module")
def group_run() -> dict[str, object]:
    return _drive(STATIC_DIR, "group_badge.js")


def test_exact_k_attack_sends_engine_offered_options_one_decision_at_a_time(
    group_run: dict[str, object],
) -> None:
    # one tile of x12 that carries its member ids but is no click target of its own
    assert group_run["groupTiles"] == 1 and group_run["memberIds"] == 12
    assert group_run["groupHasObjectId"] is False and group_run["tileIsButton"] is True
    # right-click on the badge: exact numbers 1..12 plus the way out, with the honest note
    assert group_run["menuItems"] == 13 and group_run["menuNote"] == 1
    assert group_run["defenderItems"] == [
        "Spirit Token attacks Seat 2",
        "Spirit Token attacks Seat 3",
        "Spirit Token attacks Seat 4",
    ]
    ids = group_run["ids"]
    posts = group_run["posts"]
    # K = 3, defender seat 3: exactly three answers, in order, one per engine question, each
    # with the single option that question offered for that copy and defender
    assert posts == [
        {"decision_id": f"atk-dec-{i}", "selected": [f"atk-{ids[i]}-s3"]} for i in range(3)
    ]
    assert group_run["planAfter"] is None and group_run["pendingAfter"] == "atk-dec-3"


def test_staged_multi_target_prompt_fans_out_and_only_stages_a_selection(
    group_run: dict[str, object],
) -> None:
    # the prompt asks for up to three targets: the group opens into the 12 single copies by itself
    assert group_run["fanTiles"] == 12 and group_run["fanCollapse"] == 1
    assert group_run["collapsedGroups"] == 1  # and collapses back on demand
    # badge = all copies within the decision's limit (3), exact K = 2 replaces that selection
    assert len(group_run["selectedByBadge"]) == 3
    assert group_run["selectedExactTwo"] == group_run["selectedByBadge"][:2]
    assert group_run["selectMenu"][-2] == (
        "This decision allows at most 3 selections, fewer than the 12 offered copies."
    )
    # nothing was sent: the human confirms a staged selection as before
    assert group_run["postsStaged"] == 0
    # keyboard: G on the focused group tile opens the same menu
    assert group_run["keyboardMenu"] is True


def test_a_refused_or_ignored_answer_ends_or_pins_the_attack_plan(
    group_run: dict[str, object],
) -> None:
    # 422 on the first answer: exactly that one send, the plan is gone (nothing counted), and the
    # refusal is shown
    refused = group_run["rejected"]
    assert refused["posts"] == 1 and refused["plan"] is None
    assert "did not accept" in refused["toast"]
    # an accepted answer that leaves the same decision pending is never sent twice (the
    # same-decision guard); the plan counted that one accepted answer only
    stalled = group_run["stalled"]
    assert stalled["posts"] == 1
    assert stalled["plan"] == {"remaining": 2, "answered": 1}


def test_collapsing_a_fan_hands_the_focus_to_the_group_tile(group_run: dict[str, object]) -> None:
    assert str(group_run["focusAfterCollapse"]).startswith("m:")


# ---- passing torch in the browser (#1947): geometry-free, no auto view switching ---------------
# tests/js/browser/torch.js drives the real page on the synthetic 4- and 6-seat games.


@pytest.fixture(scope="module")
def torch_run() -> dict[str, object]:
    return _drive(STATIC_DIR, "torch.js")


@pytest.mark.parametrize("run_key", ["seats4w1440", "seats6w1440", "seats6w1280"])
def test_torch_is_geometry_free_and_never_switches_the_view(
    torch_run: dict[str, object], run_key: str
) -> None:
    run = torch_run[run_key]
    seats = int(run_key[5])
    # the active and the next seat are marked; the compass (ring + arrow, no numerals, a <title>) sits
    # in the phase bar and names both, the next one as projected
    assert run["active"] == ["1"] and run["next"] == ["2"]
    compass = run["compass"]
    assert compass["inPhaseBar"] == 1 and compass["inControls"] == 0 and compass["texts"] == 0
    assert compass["role"] == "img" and compass["nodes"] == seats
    assert "next: Seat 3 (projected)" in compass["title"]
    assert "Next in turn order" in run["nextTitle"]
    # no layout change: every seat and plate rect, the table, the controls row, the phase bar, #where
    # (rect, scroll and client width, text) and the hand dock are identical with and without the torch
    assert run["geometryIdentical"] is True and run["dock"] == 211
    assert run["controlsHasNoTorchElement"] is True
    # no keyframe animation, no loop, no promoted layer
    assert run["keyframeAnimations"] == 0 and run["infinite"] == 0 and run["willChange"] == 0
    # the active seat moves with the AI turn: the ring moves, no rect changes, the view does not switch,
    # and a casting-spotlight seat keeps its shadow when it becomes the torch seat
    assert run["moved"] == {
        "focus": False,
        "active": ["2"],
        "modeBarHidden": True,
        "castingKept": True,
    }
    assert run["movedRectsIdentical"] is True
    # MP-17 (#1942): the table contracts on an elimination only. While a decision is open the applied layout
    # stays frozen; once released, a lost seat becomes a plaque (the last two survivors the final duel with its
    # FINALE banner), and a mere change of the active seat afterwards moves nothing.
    assert run["frozenWhileDecisionOpen"] is True
    assert run["lossChangedGeometry"] is True
    assert run["firstLoss"]["plaques"] == run["beforeLoss"]["plaques"] + 1
    assert run["activeChangeAfterLossIdentical"] is True
    assert run["duel"]["cls"].endswith("contracted duel") and run["duel"]["banner"] == 1
    assert run["duel"]["plaques"] == seats - 2 and run["duel"]["focus"] is False
    assert run["activeChangeInDuelIdentical"] is True


@pytest.fixture(scope="module")
def large_table_widths() -> dict[str, object]:
    return _drive(STATIC_DIR, "large_table_width.js")


@pytest.mark.parametrize("seats", [5, 6])
@pytest.mark.parametrize("width", [390, 1100, 1440])
def test_large_play_table_fits_viewport_and_keeps_combat_info_reachable(
    large_table_widths: dict[str, object], seats: int, width: int
) -> None:
    result = large_table_widths[f"{seats}x{width}"]
    assert abs(result["documentWidth"] - width) <= 1
    assert result["unreachable"] == []
    assert result["names"] == [f"Seat {i + 1}" for i in range(seats)]
    assert result["lives"] == (
        ["31", "19", "8", "0", "33"] if seats == 5 else ["31", "19", "8", "25", "0", "12"]
    )
    damage = ["16/21", "3/21", "7/21"] + (["21/21"] if seats == 6 else [])
    assert [title.split()[0] for title in result["chips"]] == damage
    sources = ["Krag, Mob Boss", "Veyra, Dawn's Herald", "Krag, Mob Boss"]
    if seats == 6:
        sources.append("Ketu, Iron Archon")
    assert all(source in title for source, title in zip(sources, result["chips"], strict=True))
    assert result["top"] == "Burnout Bolt"
    assert result["nextControl"] == "pass-to-my-turn"
    if width == 1100:
        assert result["passHitTargets"] == ["pass-once", "pass-continue", "pass-to-my-turn"]
