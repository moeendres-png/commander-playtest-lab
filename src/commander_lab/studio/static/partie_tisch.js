"use strict";
// Commander Studio, the game page as a table: the menu that holds everything a turn does not need.
// Presentation only: it moves no decision, sends nothing and never reads the game state.
(() => {
  const button = document.getElementById("game-menu-btn"), menu = document.getElementById("game-menu");
  if (!button || !menu) return;
  function show(open, { focus = false } = {}) {
    if (menu.hidden === !open) return;
    menu.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("game-menu-open", open);
    if (focus) button.focus();
  }
  button.addEventListener("click", () => show(menu.hidden));
  // a control of the menu that starts something else (new game, concede, another game) closes it
  menu.addEventListener("click", (event) => { if (event.target.closest("#top button")) show(false); });
  menu.addEventListener("change", (event) => { if (event.target.id === "game-select") show(false, { focus: true }); });
  document.addEventListener("pointerdown", (event) => { if (!menu.hidden && !event.target.closest("#game-menu, #game-menu-btn, #areas, #brand")) show(false); });
  // before the page's own Escape handling: one press closes the menu and nothing else
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || menu.hidden) return;
    event.preventDefault(); event.stopImmediatePropagation();
    show(false, { focus: true });
  }, true);
  // a card is all picture now: the browser's own picture drag would cancel the drag of the card
  document.addEventListener("dragstart", (event) => { if (event.target.tagName === "IMG") event.preventDefault(); });
})();
