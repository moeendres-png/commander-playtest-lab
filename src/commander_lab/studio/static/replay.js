"use strict";
// Pure replay navigation helpers for a finished game in Commander Studio (Issue #1530).
// Operates strictly on the frames already loaded in the page: no network calls, no DOM access,
// no rules computation. Available for finished games and for running AI-vs-AI games; never while
// a game with human seats is still running (the AI hands are hidden until it ends).
const StudioReplay = (() => {
  function isPass(frame) {
    return Boolean(
      frame &&
      frame.decision_class === "priority" &&
      Array.isArray(frame.chosen) &&
      frame.chosen.length === 1 &&
      frame.chosen[0] === "Pass priority"
    );
  }

  function isMinor(frame) {
    return Boolean(frame && (isPass(frame) || frame.decision_class === "mana_payment"));
  }

  function clampIndex(frames, index) {
    if (!Array.isArray(frames) || frames.length === 0) return 0;
    const raw = Number.isFinite(index) ? Math.trunc(index) : 0;
    return Math.max(0, Math.min(frames.length - 1, raw));
  }

  // Replay controls need at least one loaded frame. A running game with human seats never offers
  // them (hidden information: the AI hands are revealed only once the game has ended). A running
  // AI-vs-AI game keeps them (nothing hidden). A finished game needs its result; one with human
  // seats additionally needs the server's reveal of the AI hands.
  function isReplayAvailable(state) {
    if (!state || typeof state !== "object") return false;
    if (!Array.isArray(state.frames) || state.frames.length === 0) return false;
    if (state.running) return !state.interactive;
    if (!state.result) return false;
    return state.interactive ? Boolean(state.handsRevealed) : true;
  }

  // Unique turn numbers in order of first appearance, each paired with its start frame index.
  function listTurns(frames) {
    if (!Array.isArray(frames) || frames.length === 0) return [];
    const seen = new Set();
    const turns = [];
    for (let i = 0; i < frames.length; i += 1) {
      const frame = frames[i];
      const turn = frame && Number.isInteger(frame.turn) ? frame.turn : null;
      if (turn === null || seen.has(turn)) continue;
      seen.add(turn);
      turns.push({ turn, index: i });
    }
    return turns;
  }

  function stepForward(frames, index, skipMinor = false) {
    if (!Array.isArray(frames) || frames.length === 0) return 0;
    let next = clampIndex(frames, index) + 1;
    if (next >= frames.length) return frames.length - 1;
    if (skipMinor) {
      while (next < frames.length - 1 && isMinor(frames[next])) next += 1;
    }
    return clampIndex(frames, next);
  }

  function stepBackward(frames, index, skipMinor = false) {
    if (!Array.isArray(frames) || frames.length === 0) return 0;
    let next = clampIndex(frames, index) - 1;
    if (next <= 0) return 0;
    if (skipMinor) {
      while (next > 0 && isMinor(frames[next])) next -= 1;
    }
    return clampIndex(frames, next);
  }

  // First frame index of turnNumber, or the closest valid turn start index if turnNumber is absent.
  function jumpToTurn(frames, turnNumber) {
    if (!Array.isArray(frames) || frames.length === 0) return 0;
    const turns = listTurns(frames);
    if (turns.length === 0) return 0;
    const wanted = Number(turnNumber);
    if (!Number.isFinite(wanted)) return 0;
    const exact = turns.find((entry) => entry.turn === wanted);
    if (exact) return exact.index;
    let best = turns[0];
    let bestDiff = Math.abs(best.turn - wanted);
    for (let i = 1; i < turns.length; i += 1) {
      const diff = Math.abs(turns[i].turn - wanted);
      if (diff < bestDiff) {
        best = turns[i];
        bestDiff = diff;
      }
    }
    return best.index;
  }

  // Start frame index of the previous turn, or 0 when already in the first turn (or before it).
  function prevTurn(frames, index) {
    if (!Array.isArray(frames) || frames.length === 0) return 0;
    const cur = clampIndex(frames, index);
    const turns = listTurns(frames);
    let pos = -1;
    for (let i = 0; i < turns.length; i += 1) {
      if (turns[i].index <= cur) pos = i;
      else break;
    }
    if (pos <= 0) return 0;
    return turns[pos - 1].index;
  }

  // Start frame index of the next turn, or the last frame index when already in the final turn.
  function nextTurn(frames, index) {
    if (!Array.isArray(frames) || frames.length === 0) return 0;
    const cur = clampIndex(frames, index);
    const turns = listTurns(frames);
    for (let i = 0; i < turns.length; i += 1) {
      if (turns[i].index > cur) return turns[i].index;
    }
    return frames.length - 1;
  }

  // ---- Event index (#2032, Bold-UX C5): a classified second view over the same frames -------
  // The index reuses the log's one classification (StudioBoardUX.classifyLogEntry): the caller
  // injects it as classifyFn(frame, facts) -> info, so this module grows no classifier of its
  // own and the log and the index can never disagree about a frame's card or class. The kind
  // mapping mirrors the ticker's (#1943): a cast of the acting seat's own commander (published
  // in frame.commanders or in the seat's command zone) is a "commander" event, other casts are
  // "spell", attacks and blocks are "combat", mana decisions are "mana", an elimination is a
  // "death" — the lost flip between two consecutive frames, the same published-value difference
  // the log's elimination lines and the ticker use — and everything else the classifier
  // returns (trigger, land, target, mulligan, choice, action) stays "other": shown as what it
  // is, never renamed into a class it does not have. Minor frames (passes, mana payments) are
  // skipped exactly like the log skips them. An entry without a recognised card keeps
  // cardName: null and carries the classification's own text as its label — no name is guessed.
  const EVENT_INDEX_KINDS = ["spell", "combat", "death", "commander", "mana", "other"];
  const EVENT_INDEX_FILTERS = [
    { kind: "all", label: "All" },
    { kind: "spell", label: "Spells" },
    { kind: "combat", label: "Combat" },
    { kind: "death", label: "Deaths" },
    { kind: "commander", label: "Commander" },
    { kind: "mana", label: "Mana" },
    { kind: "other", label: "Other" },
  ];
  // Render cap for the index list in the page: the model always holds the full list; the page
  // renders at most this many rows before the reader expands it (long games run to 1,000+
  // frames, and an unbounded list would bury the page — the same reason the log collapses
  // its runs).
  const EVENT_INDEX_RENDER_LIMIT = 150;

  function eventKindFor(info, frame) {
    if (!info || typeof info !== "object") return "other";
    if (info.kind === "cast") {
      const seat = frame && Number.isInteger(frame.seat) ? frame.seat : null;
      if (seat !== null && info.cardName) {
        const owned = frame.commanders && frame.commanders[seat] && Array.isArray(frame.commanders[seat].commanders)
          ? frame.commanders[seat].commanders.map((c) => c && c.name)
          : [];
        const player = frame.players && Array.isArray(frame.players)
          ? frame.players.find((p) => p && p.seat === seat)
          : null;
        const inCommandZone = player && Array.isArray(player.command) ? player.command : [];
        if (owned.includes(info.cardName) || inCommandZone.includes(info.cardName)) return "commander";
      }
      return "spell";
    }
    if (info.kind === "attack" || info.kind === "block") return "combat";
    if (info.kind === "mana") return "mana";
    return "other";
  }

  // Flat event list over the recorded frames, in frame order. Deaths of a frame are emitted
  // before that frame's own classified entry — the log's order (its elimination line precedes
  // the frame's tile). A seat counts once, at the first frame that publishes it as lost; a
  // seat already lost in the first frame it appears in is not attributed to a frame (the
  // ticker's rule in detectTickerEliminations — no flip, no death entry).
  function buildEventIndex(frames, classifyFn, facts) {
    if (!Array.isArray(frames) || typeof classifyFn !== "function") return [];
    const events = [];
    for (let i = 0; i < frames.length; i += 1) {
      const frame = frames[i];
      if (!frame || typeof frame !== "object") continue;
      const turn = Number.isInteger(frame.turn) ? frame.turn : null;
      if (Array.isArray(frame.players)) {
        const before = i > 0 ? frames[i - 1] : null;
        const beforePlayers = before && Array.isArray(before.players) ? before.players : [];
        for (const player of frame.players) {
          if (!player || !player.lost || !Number.isInteger(player.seat)) continue;
          const old = beforePlayers.find((entry) => entry && entry.seat === player.seat);
          if (old && !old.lost) {
            events.push({
              frameIndex: i,
              kind: "death",
              label: "Player eliminated",
              cardName: null,
              seat: player.seat,
              turn,
              icon: "☠",
            });
          }
        }
      }
      if (isMinor(frame)) continue;
      let info = null;
      try {
        info = classifyFn(frame, facts);
      } catch (error) {
        info = null;
      }
      if (!info || typeof info !== "object") continue;
      events.push({
        frameIndex: i,
        kind: eventKindFor(info, frame),
        label: info.shortText || info.fullText || "",
        cardName: info.cardName || null,
        seat: Number.isInteger(frame.seat) ? frame.seat : null,
        turn,
        icon: info.icon || "",
      });
    }
    return events;
  }

  const LIFE_CHANGES_FILTER = { kind: "life", label: "Life changes" };

  function lifeTotalsBySeat(frame) {
    const totals = new Map();
    for (const player of frame.players) {
      if (!player || !Number.isSafeInteger(player.seat) || player.seat < 0) continue;
      // A duplicate identity is ambiguous, even if only one of its rows contains life.
      totals.set(player.seat, totals.has(player.seat) ? null : player.life);
    }
    return totals;
  }

  // This is a separate, opt-in projection. The normal event index, including its log
  // classifications and skipped minor decisions, is unchanged. Life is sampled from the
  // two snapshots, not derived from the decision, so even a pass may publish a change.
  function buildLifeChangeIndex(frames) {
    if (!Array.isArray(frames)) return [];
    const events = [];
    for (let i = 1; i < frames.length; i += 1) {
      const before = frames[i - 1];
      const after = frames[i];
      if (!Array.isArray(before?.players) || !Array.isArray(after?.players)) continue;
      // Page positions are compacted by the reader. A skipped log record still leaves a
      // gap in the recorded frame number (n), across which no adjacent change is known.
      if (!Number.isSafeInteger(before.n) || !Number.isSafeInteger(after.n) || after.n !== before.n + 1) continue;
      const previous = lifeTotalsBySeat(before);
      const changes = [];
      for (const [seat, newLife] of lifeTotalsBySeat(after)) {
        const oldLife = previous.get(seat);
        if (!Number.isSafeInteger(oldLife) || !Number.isSafeInteger(newLife) || oldLife === newLife) continue;
        const delta = newLife - oldLife;
        if (Number.isSafeInteger(delta)) changes.push({ seat, oldLife, newLife, delta });
      }
      if (!changes.length) continue;
      changes.sort((a, b) => a.seat - b.seat);
      const label = changes.map(({ seat, oldLife, newLife, delta }) =>
        `Seat ${seat + 1}: ${oldLife} → ${newLife} (${delta > 0 ? "+" : ""}${delta})`
      ).join(" · ");
      events.push({
        frameIndex: i, kind: LIFE_CHANGES_FILTER.kind, label, changes,
        turn: Number.isInteger(after.turn) ? after.turn : null,
      });
    }
    return events;
  }

  function filterEventIndex(events, kindOrOpts) {
    const list = Array.isArray(events) ? events : [];
    const opts = typeof kindOrOpts === "string" ? { kind: kindOrOpts } : (kindOrOpts || {});
    const kind = opts.kind || "all";
    const query = typeof opts.query === "string" ? opts.query.trim().toLowerCase() : "";
    const knownKind = EVENT_INDEX_KINDS.includes(kind) || kind === LIFE_CHANGES_FILTER.kind;
    return list.filter((event) => {
      if (!event) return false;
      if (knownKind && event.kind !== kind) return false;
      if (query) {
        const hay = `${event.label || ""} ${event.cardName || ""} ${event.kind || ""}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }

  function buildEliminationRecaps(events, limit = 10) {
    const list = Array.isArray(events) ? events : [];
    const maxItems = Math.max(1, Number(limit) || 10);
    const recaps = [];
    for (let i = 0; i < list.length; i += 1) {
      const ev = list[i];
      if (!ev || ev.kind !== "death") continue;
      const start = Math.max(0, i - maxItems + 1);
      const turnLabel = ev.turn !== null && ev.turn !== undefined ? ev.turn : "?";
      recaps.push({
        seat: ev.seat,
        turn: ev.turn,
        frameIndex: ev.frameIndex,
        heading: `Eliminated on turn ${turnLabel}`,
        events: list.slice(start, i + 1),
      });
    }
    return recaps;
  }

  function renderEventIndex(h, events, opts) {
    const cfg = opts || {};
    const filtered = filterEventIndex(events, { kind: cfg.kind || "all", query: cfg.query || "" });
    const shown = filtered.slice(0, EVENT_INDEX_RENDER_LIMIT);
    const recaps = buildEliminationRecaps(events, cfg.elimLimit || 10);
    return h("div", { class: "event-index-box" },
      h("div", { class: "event-index-controls" },
        h("input", {
          type: "search",
          class: "event-index-search",
          placeholder: "Search event or card…",
          value: cfg.query || "",
          oninput: (ev) => {
            if (typeof cfg.onQueryChange === "function") cfg.onQueryChange(ev && ev.target ? ev.target.value : "");
          },
        }),
        h("div", { class: "event-index-filters" }, EVENT_INDEX_FILTERS.map((f) => h("button", {
          type: "button",
          class: `btn-sm${(cfg.kind || "all") === f.id ? " active" : ""}`,
          "data-event-kind": f.id,
          onclick: () => {
            if (typeof cfg.onKindChange === "function") cfg.onKindChange(f.id);
          },
        }, f.label)))),
      h("ul", { class: "event-index-list" }, shown.map((ev) => h("li", {
        class: "event-index-row",
        "data-frame-index": ev.frameIndex,
        onclick: () => {
          if (typeof cfg.onJump === "function") cfg.onJump(ev);
        },
      }, `T${ev.turn ?? "?"} · Seat ${ev.seat ?? "?"} · ${ev.label || ev.kind}`))),
      recaps.length
        ? h("div", { class: "elim-recap-box" }, recaps.map((recap) => h("div", { class: "elim-recap-item" },
          h("strong", {}, `${recap.heading} (Seat ${recap.seat ?? "?"})`),
          h("ul", {}, recap.events.map((re) => h("li", {}, `T${re.turn ?? "?"} · ${re.label || re.kind}`))))))
        : null);
  }

  // The event one step from the view's current frame within the (filtered) stream: Down takes
  // the first event on a later frame, Up the last event on an earlier frame; at the ends the
  // walk stays on the first/last event instead of leaving the stream. Null only when the
  // stream is empty. Frame-based like stepForward/stepBackward — the view's position is a
  // frame, and several events on one frame are walked as one stop.
  function stepEvent(events, frameIndex, direction) {
    if (!Array.isArray(events) || !events.length) return null;
    if (direction >= 0) {
      for (let i = 0; i < events.length; i += 1) {
        if (events[i] && events[i].frameIndex > frameIndex) return events[i];
      }
      return events[events.length - 1];
    }
    for (let i = events.length - 1; i >= 0; i -= 1) {
      if (events[i] && events[i].frameIndex < frameIndex) return events[i];
    }
    return events[0];
  }

  return {
    isPass,
    isMinor,
    isReplayAvailable,
    listTurns,
    stepForward,
    stepBackward,
    jumpToTurn,
    prevTurn,
    nextTurn,
    EVENT_INDEX_KINDS,
    EVENT_INDEX_FILTERS,
    EVENT_INDEX_RENDER_LIMIT,
    LIFE_CHANGES_FILTER,
    buildLifeChangeIndex,
    buildEventIndex,
    filterEventIndex,
    buildEliminationRecaps,
    renderEventIndex,
    stepEvent,
  };
})();
if (typeof module !== "undefined") module.exports = StudioReplay;
