"use strict";
// Decoupled, non-blocking animation pipeline for PLAY (#1937, MP-12). Two layers, strictly apart:
// the state DOM in partie.js renders every snapshot immediately (prompts are usable at once), and
// this module only replays the *movement* of board cards cosmetically afterwards (FLIP via WAAPI).
// Animations never block input, never delay a render and never show a state the engine did not
// publish: a click finishes every running animation at once (animation.finish()), a new snapshot
// finishes the previous snapshot's animations before its own start, and a hard watchdog ends any
// animation that outlives its budget. Only transform and opacity are ever animated; layers are
// promoted dynamically (will-change) under a hard cap instead of statically on every card.
const StudioMotion = (() => {
  // Issue #1937: at most 20 promoted layers at any time.
  const LAYER_CAP = 20;
  // FEELS pitfall V-07 (#1977): every temporary flight object has a hard watchdog TTL of at most
  // 2,500 ms and is cleaned up on every full sync.
  const WATCHDOG_MS = 2500;
  // FEELS timing basis: standard motion stays under 300 ms with the ease-out curve
  // cubic-bezier(0, 0, 0.2, 1); a board row closing its gap after a death runs 200 ms ease-out.
  const MOVE_MS = 200;
  // FEELS: a reveal enters in 150 ms ease-out; under reduced motion, motion is replaced by
  // 150 ms opacity crossfades.
  const ENTER_MS = 150;
  const EASING = "cubic-bezier(0, 0, 0.2, 1)";
  // FEELS combat anatomy: stagger of at most 35 ms per creature; FEELS pitfall V-03: a cascade of
  // more than 10 similar events is compressed into at most 1.5 s in total.
  const PACING_STEP_MS = 35;
  const PACING_WINDOW_MS = 1500;
  // A move of at most this many pixels is layout noise (scrollbars, rounding), not a movement.
  const MIN_MOVE_PX = 1;
  const SPEED_STORAGE_KEY = "studio.play.motionSpeed";
  // Issue #1937: exactly the three cosmetic speed levels 1x, 2x and Instant. This is independent
  // of the server-side AI delay (#speed / ai_delay_ms), which it never touches.
  const SPEED_LEVELS = [
    { id: "1x", factor: 1, label: "1×" },
    { id: "2x", factor: 2, label: "2×" },
    { id: "instant", factor: Infinity, label: "Instant" },
  ];
  const DEFAULT_SPEED_ID = "1x";

  function normalizeSpeedId(id) {
    return SPEED_LEVELS.some((level) => level.id === id) ? id : DEFAULT_SPEED_ID;
  }

  function speedFactor(id) {
    const level = SPEED_LEVELS.find((entry) => entry.id === normalizeSpeedId(id));
    return level ? level.factor : 1;
  }

  // The duration one cosmetic animation of the given kind ("move" | "enter") runs at a speed
  // level. 0 means: do not animate at all, the state DOM already shows the final state.
  // Reduced motion kills every movement (FEELS: no wide flight arcs under reduced motion) but
  // keeps the 150 ms opacity crossfade for things that newly appear.
  function planFor(kind, speedId, reduced) {
    const factor = speedFactor(speedId);
    if (kind === "move") {
      if (reduced || !Number.isFinite(factor)) return 0;
      return Math.round(MOVE_MS / factor);
    }
    if (!Number.isFinite(factor)) return 0;
    if (reduced) return ENTER_MS;
    return Math.round(ENTER_MS / factor);
  }

  // KI pacing: the cosmetic animations of one snapshot form a batch; item `index` of `count`
  // starts this many ms after the batch start so a cascade stays readable instead of firing all
  // at once. The step is compressed so the whole batch starts inside PACING_WINDOW_MS.
  function pacingDelayMs(index, count, speedId, reduced) {
    const factor = speedFactor(speedId);
    if (reduced || !Number.isFinite(factor) || count <= 1 || index <= 0) return 0;
    const step = Math.min(PACING_STEP_MS, Math.floor(PACING_WINDOW_MS / count));
    return Math.round((index * step) / factor);
  }

  // FLIP plan from two position maps (id -> {x, y}): cards present in both that actually moved
  // get the inverse offset they must start from; cards only in `after` enter. Cards only in
  // `before` are gone with the state render itself — the cosmetic layer never resurrects them
  // (a ghost overlay could cover the board, FEELS pitfall V-07).
  function planFlips(before, after) {
    const moves = [];
    const enters = [];
    if (!before || !after) return { moves, enters };
    for (const [id, pos] of after) {
      const old = before.get(id);
      if (!old) {
        enters.push(id);
        continue;
      }
      const dx = old.x - pos.x;
      const dy = old.y - pos.y;
      if (Math.abs(dx) > MIN_MOVE_PX || Math.abs(dy) > MIN_MOVE_PX) moves.push({ id, dx, dy });
    }
    return { moves, enters };
  }

  // Keyframes touch transform and opacity only — nothing here may trigger layout or paint.
  function moveKeyframes(dx, dy) {
    return [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }];
  }

  function enterKeyframes() {
    return [{ opacity: "0" }, { opacity: "1" }];
  }

  // The layer budget: at most `cap` elements carry will-change at any moment. Animations beyond
  // the budget still run, just without promotion — the cap limits GPU layers, not the truth.
  class LayerBudget {
    constructor(cap) {
      this.cap = cap;
      this.used = 0;
    }

    tryAcquire() {
      if (this.used >= this.cap) return false;
      this.used += 1;
      return true;
    }

    release() {
      if (this.used > 0) this.used -= 1;
    }

    get active() {
      return this.used;
    }

    reset() {
      this.used = 0;
    }
  }

  // ---- DOM adapter (browser only; every entry point degrades to a no-op without a DOM) ----
  const budget = new LayerBudget(LAYER_CAP);
  const running = new Set();
  let installed = false;
  let speedId = null;

  function reducedMotion() {
    return typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
      : false;
  }

  function storedSpeedId() {
    try {
      return normalizeSpeedId(window.localStorage.getItem(SPEED_STORAGE_KEY));
    } catch (error) {
      return DEFAULT_SPEED_ID; /* view setting only */
    }
  }

  function getSpeedId() {
    if (speedId === null) speedId = typeof window !== "undefined" ? storedSpeedId() : DEFAULT_SPEED_ID;
    return speedId;
  }

  function setSpeedId(id) {
    speedId = normalizeSpeedId(id);
    try {
      window.localStorage.setItem(SPEED_STORAGE_KEY, speedId);
    } catch (error) { /* view setting only */ }
    if (speedId === "instant") finishAll();
    return speedId;
  }

  function captureElements(root) {
    const found = new Map();
    if (!root || typeof root.querySelectorAll !== "function") return found;
    for (const el of root.querySelectorAll("[data-object-id]")) {
      const id = el.dataset && el.dataset.objectId;
      if (!id || typeof el.getBoundingClientRect !== "function") continue;
      const rect = el.getBoundingClientRect();
      found.set(id, { el, x: rect.left, y: rect.top });
    }
    return found;
  }

  // Positions of all board cards under `root`, taken before the state render replaces them.
  function captureRects(root) {
    const rects = new Map();
    for (const [id, entry] of captureElements(root)) rects.set(id, { x: entry.x, y: entry.y });
    return rects;
  }

  function cleanup(entry) {
    if (entry.done) return;
    entry.done = true;
    if (entry.timer !== null) clearTimeout(entry.timer);
    if (entry.promoted) {
      budget.release();
      entry.el.style.willChange = entry.prevWillChange;
    }
    entry.el.style.transition = entry.prevTransition;
    running.delete(entry);
  }

  function startOne(el, keyframes, timing, kind) {
    if (typeof el.animate !== "function") return false;
    const promoted = budget.tryAcquire();
    const entry = {
      el,
      animation: null,
      timer: null,
      promoted,
      prevWillChange: el.style.willChange || "",
      prevTransition: el.style.transition || "",
      done: false,
    };
    if (promoted) el.style.willChange = kind === "move" ? "transform" : "opacity";
    // The board's own CSS transitions transform on .card; a FLIP inverse transform must apply
    // instantly, not transition, so the transition is muted while the animation runs.
    el.style.transition = "none";
    let animation;
    try {
      animation = el.animate(keyframes, timing);
    } catch (error) {
      if (promoted) budget.release();
      el.style.willChange = entry.prevWillChange;
      el.style.transition = entry.prevTransition;
      return false;
    }
    entry.animation = animation;
    running.add(entry);
    animation.onfinish = () => cleanup(entry);
    animation.oncancel = () => cleanup(entry);
    entry.timer = setTimeout(() => {
      try {
        animation.finish();
      } catch (error) { /* already finished or cancelled */ }
      cleanup(entry);
    }, WATCHDOG_MS);
    if (entry.timer && typeof entry.timer.unref === "function") entry.timer.unref();
    return true;
  }

  // Ends every running animation at its final state, synchronously restoring styles and budget.
  // This is what a click does (issue: animation.finish()), and what a new snapshot does first so
  // cosmetics can never lag behind the engine's state (A-28 desync risk).
  function finishAll() {
    for (const entry of [...running]) {
      try {
        entry.animation.finish();
      } catch (error) { /* already finished or cancelled */ }
      cleanup(entry);
    }
  }

  // Replays the movement between the captured `before` positions and the board as it stands now.
  // Returns how many cosmetic animations were started. Never throws into the render path.
  function playSnapshot(root, before, options = {}) {
    finishAll();
    if (!root || !before) return 0;
    const level = options.speedId !== undefined ? normalizeSpeedId(options.speedId) : getSpeedId();
    const reduced = options.reducedMotion !== undefined ? Boolean(options.reducedMotion) : reducedMotion();
    const after = captureElements(root);
    const afterRects = new Map();
    for (const [id, entry] of after) afterRects.set(id, { x: entry.x, y: entry.y });
    const plan = planFlips(before, afterRects);
    const items = [
      ...plan.moves.map((move) => ({ kind: "move", id: move.id, dx: move.dx, dy: move.dy })),
      ...plan.enters.map((id) => ({ kind: "enter", id })),
    ];
    let started = 0;
    items.forEach((item, index) => {
      const target = after.get(item.id);
      if (!target) return;
      const duration = planFor(item.kind, level, reduced);
      if (duration <= 0) return;
      const keyframes = item.kind === "move" ? moveKeyframes(item.dx, item.dy) : enterKeyframes();
      const timing = {
        duration,
        delay: pacingDelayMs(index, items.length, level, reduced),
        easing: EASING,
        fill: "backwards",
      };
      if (startOne(target.el, keyframes, timing, item.kind)) started += 1;
    });
    return started;
  }

  // One pointer press anywhere ends all flight animations at once (issue #1937).
  function install(target) {
    if (installed || !target || typeof target.addEventListener !== "function") return;
    installed = true;
    target.addEventListener("pointerdown", () => finishAll());
  }

  return {
    LAYER_CAP,
    WATCHDOG_MS,
    MOVE_MS,
    ENTER_MS,
    EASING,
    PACING_STEP_MS,
    PACING_WINDOW_MS,
    SPEED_STORAGE_KEY,
    SPEED_LEVELS,
    DEFAULT_SPEED_ID,
    normalizeSpeedId,
    speedFactor,
    planFor,
    pacingDelayMs,
    planFlips,
    moveKeyframes,
    enterKeyframes,
    LayerBudget,
    captureRects,
    playSnapshot,
    finishAll,
    getSpeedId,
    setSpeedId,
    reducedMotion,
    install,
    activeCount: () => running.size,
    promotedCount: () => budget.active,
  };
})();
if (typeof module !== "undefined") module.exports = StudioMotion;
