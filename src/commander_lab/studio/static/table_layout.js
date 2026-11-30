"use strict";
// PLAY table geometry (#1933): seat grid columns and the paged permanent rows with ◀ +N ▶ pills.
// Pure helpers plus one small DOM pass (fitRows). The page decides no rule: it only fits tiles
// that the frame already carries into the width it has, and says how many it did not show.

// The card floors 72x88 (own) and 60x74 (opponent) live in partie.css as --card-w/h-own/opp. They are project
// design thresholds, not published standards. The only published size here is WCAG 2.5.8: an interactive
// target is at least 24x24 CSS px; every pill and button of the table keeps that minimum.
const StudioTableLayout = (() => {
  const GAP = 4;
  const PILL_WIDTH = 46;
  const offsets = new Map();

  // 1 seat: one column; 2-4 seats: 2x2; 5-6 seats: the 3-column survey grid (3+2 or 3+3)
  function columnsFor(seatCount) {
    const n = Math.trunc(Number(seatCount));
    if (!Number.isFinite(n) || n <= 1) return 1;
    return n >= 5 ? 3 : 2;
  }

  // Which tiles of a row show. widths: the width of each tile; avail: the row width; offset: first
  // tile shown. A row that fits whole shows no pills; otherwise both pill slots are reserved so the
  // window does not jump, and at least one tile always shows.
  function windowFor(widths, avail, gap, pillWidth, offset) {
    const list = Array.isArray(widths) ? widths : [];
    const total = list.length;
    const g = Number.isFinite(gap) ? gap : GAP;
    const whole = list.reduce((sum, w) => sum + w, 0) + Math.max(0, total - 1) * g;
    if (total === 0 || whole <= avail) return { start: 0, end: total, left: 0, right: 0, paged: false };
    const room = Math.max(0, avail - 2 * (pillWidth + g));
    const start = Math.max(0, Math.min(total - 1, Math.trunc(Number(offset)) || 0));
    let used = 0;
    let end = start;
    while (end < total) {
      const next = used + (end > start ? g : 0) + list[end];
      if (next > room && end > start) break;
      used = next;
      end += 1;
    }
    // a last page that would leave a gap on the right slides back to fill the row
    let from = start;
    if (end === total) {
      let fill = used;
      while (from > 0 && fill + g + list[from - 1] <= room) { from -= 1; fill += g + list[from]; }
    }
    return { start: from, end, left: from, right: total - end, paged: true };
  }

  function pillLabels(win) {
    return {
      prev: win && win.left > 0 ? `◀ +${win.left}` : null,
      next: win && win.right > 0 ? `+${win.right} ▶` : null,
    };
  }

  // A hidden tile that attacks, blocks, is offered by the pending decision (data-click-key) or is picked must not
  // vanish silently: the pill turns into an alert. Display only; the engine's options are not touched.
  function pillAlert(hiddenTiles) {
    return (Array.isArray(hiddenTiles) ? hiddenTiles : []).some((tile) => Boolean(tile && (tile.attacking || tile.blocking || tile.clickable || tile.picked)));
  }
  function alertLabel(label, alert) { return alert ? `⚠ ${label}` : label; }

  function makePill(kind, onClick) {
    const pill = document.createElement("button");
    pill.type = "button";
    pill.className = `row-pill ${kind}`;
    pill.addEventListener("click", onClick);
    return pill;
  }

  // Fits every .perm-row under root. The tiles stay in the DOM (hidden), so counts and clicks of the
  // visible window are exactly the frame's; the offset of a row survives a redraw (row key).
  function fitRow(row) {
    const tiles = [...row.children].filter((el) => el.classList.contains("perm"));
    for (const tile of tiles) tile.classList.remove("paged-out");
    for (const pill of row.querySelectorAll(":scope > .row-pill")) pill.remove();
    const key = row.dataset.rowKey || "";
    const widths = tiles.map((tile) => tile.offsetWidth);
    const win = windowFor(widths, row.clientWidth, GAP, PILL_WIDTH, offsets.get(key) || 0);
    row.classList.toggle("paged", win.paged);
    if (!win.paged) return;
    tiles.forEach((tile, i) => { if (i < win.start || i >= win.end) tile.classList.add("paged-out"); });
    const labels = pillLabels(win);
    const alertOf = (list) => pillAlert(list.map((tile) => ({ attacking: tile.classList.contains("attacking"), blocking: tile.classList.contains("blocking"), clickable: tile.hasAttribute("data-click-key"), picked: tile.classList.contains("picked") })));
    const move = (to) => { offsets.set(key, Math.max(0, to)); fitRow(row); };
    if (labels.prev) {
      const hidden = tiles.slice(0, win.start);
      const alert = alertOf(hidden);
      const pill = makePill("prev", () => move(win.start - Math.max(1, win.end - win.start)));
      pill.textContent = alertLabel(labels.prev, alert);
      pill.title = `${win.left} more to the left`;
      pill.classList.toggle("alert", alert);
      row.prepend(pill);
    }
    if (labels.next) {
      const hidden = tiles.slice(win.end);
      const alert = alertOf(hidden);
      const pill = makePill("next", () => move(win.end));
      pill.textContent = alertLabel(labels.next, alert);
      pill.title = `${win.right} more to the right`;
      pill.classList.toggle("alert", alert);
      row.append(pill);
    }
  }
  function fitRows(root) {
    if (!root || !root.querySelectorAll) return;
    for (const row of root.querySelectorAll(".perm-row")) {
      if (row.closest(".focus-mode .seat.focused")) { for (const t of row.querySelectorAll(".paged-out")) t.classList.remove("paged-out"); continue; }
      fitRow(row);
    }
  }
  function observe(root) {
    if (!root || typeof ResizeObserver === "undefined" || root.dataset.layoutObserved) return;
    root.dataset.layoutObserved = "1";
    let width = root.clientWidth;
    new ResizeObserver(() => { if (root.clientWidth !== width) { width = root.clientWidth; fitRows(root); } }).observe(root);
  }

  return { GAP, PILL_WIDTH, columnsFor, windowFor, pillLabels, pillAlert, alertLabel, fitRows, observe };
})();
if (typeof globalThis !== "undefined") globalThis.StudioTableLayout = StudioTableLayout;
if (typeof module !== "undefined") module.exports = StudioTableLayout;
