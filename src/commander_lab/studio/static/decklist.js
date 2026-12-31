"use strict";
// Commander Studio: a deck built elsewhere comes in as a text list. The server reads and checks it; a
// list with a problem is not stored. The same deck with a changed list becomes its next revision.

const StudioDeckList = (() => {
  // The first problems of a refused list, in the language of the page.
  function problems(detail, english) {
    const list = detail && Array.isArray(detail.problems) ? detail.problems : [];
    const words = (item) => (english ? item.message_en || item.message : item.message);
    if (list.length) return list.map(words).filter(Boolean);
    return [detail && typeof detail === "object" ? words(detail) : null].filter(Boolean);
  }
  // A deck of the deck builder is changed there; here it is no target for a new revision.
  const targets = (decks) => (decks || []).filter((deck) => !/^pd-[0-9a-f]{12}$/.test(deck.deck_id));
  const pure = { problems, targets };
  if (typeof document === "undefined" || typeof StudioUI === "undefined") return pure;
  const { el, num, api, workspaceText: t } = StudioUI;
  const SHOWN = 12;

  // options: decks (the answer of /api/decks), stored(answer) after a successful save.
  function mount(root, { decks, stored }) {
    const target = el("select", { id: "deck-entry-target" },
      el("option", { value: "" }, t("A new deck", "Ein neues Deck")),
      targets(decks).map((deck) => el("option", { value: deck.deck_id }, t(`New revision of ${deck.name}`, `Neuer Stand von ${deck.name}`))));
    const name = el("input", { type: "text", maxLength: 80, autocomplete: "off", placeholder: t("Name (optional)", "Name (freiwillig)") });
    const note = el("input", { type: "text", maxLength: 500, autocomplete: "off", placeholder: t("What changed? (optional)", "Was ist neu? (freiwillig)") });
    const text = el("textarea", { rows: 10, spellcheck: false, required: true, placeholder: "Commander\n1 Chulane, Teller of Tales\n\nDeck\n1 Sol Ring\n…" });
    const answer = el("div", { role: "status", class: "deck-entry-answer" });
    const save = el("button", { type: "submit", class: "primary" }, t("Check and save", "Prüfen und speichern"));
    const nameLabel = el("label", {}, el("span", {}, "Name"), name);
    target.addEventListener("change", () => { nameLabel.hidden = Boolean(target.value); });
    const form = el("form", { class: "deck-entry-form" },
      el("label", {}, el("span", {}, t("Save as", "Speichern als")), target), nameLabel,
      el("label", {}, el("span", {}, t("Note", "Notiz")), note),
      el("label", { class: "wide" }, el("span", {}, t("Deck list: one card per line, with its number", "Deckliste: eine Karte je Zeile, mit Anzahl")), text),
      el("div", { class: "wide deck-entry-actions" }, save), answer);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (save.disabled) return;
      save.disabled = true;
      answer.replaceChildren(t("Checking …", "Wird geprüft …"));
      try {
        const body = { text: text.value, note: note.value.trim() };
        if (target.value) body.deck_id = target.value; else if (name.value.trim()) body.name = name.value.trim();
        const made = await api("/api/decks/from-list", "POST", body);
        answer.replaceChildren(el("p", { class: "good-text" }, made.unchanged
          ? t(`${made.name} already holds exactly this list.`, `${made.name} enthält genau diese Liste schon.`)
          : t(`Saved: ${made.name}, ${num(made.count)} cards.`, `Gespeichert: ${made.name}, ${num(made.count)} Karten.`)));
        text.value = ""; note.value = "";
        if (stored) await stored(made);
      } catch (error) {
        const found = problems(error && error.detail, StudioUI.workspaceEnglish());
        const lines = found.length ? found : [StudioUI.workspaceEnglish() ? StudioUI.englishError(error) : StudioUI.germanError(error)];
        answer.replaceChildren(el("p", {}, t("Not saved:", "Nicht gespeichert:")),
          el("ul", {}, lines.slice(0, SHOWN).map((line) => el("li", {}, line))),
          lines.length > SHOWN ? el("p", { class: "muted" }, t(`and ${num(lines.length - SHOWN)} more`, `und ${num(lines.length - SHOWN)} weitere`)) : "");
      } finally { save.disabled = false; }
    });
    root.replaceChildren(form);
  }
  return { ...pure, mount };
})();
if (typeof module !== "undefined") module.exports = StudioDeckList;
