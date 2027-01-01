// Pasted deck lists: what a refused list says and which decks may get a new revision (#2674).
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const { problems, targets } = createRequire(import.meta.url)("../../src/commander_lab/studio/static/decklist.js");

test("a refused list names its problems in the language of the page", () => {
  const detail = { problems: [{ message: "Zeile 3: unbekannt", message_en: "Line 3: unknown" }, { message: "nur deutsch" }] };
  assert.deepEqual(problems(detail, true), ["Line 3: unknown", "nur deutsch"]);
  assert.deepEqual(problems(detail, false), ["Zeile 3: unbekannt", "nur deutsch"]);
});

test("a refusal without a list of problems is its own message, anything else is none", () => {
  assert.deepEqual(problems({ message: "Zu lang", message_en: "Too long" }, true), ["Too long"]);
  for (const detail of [undefined, null, "boom", {}, { problems: [] }]) assert.deepEqual(problems(detail, true), []);
});

test("a deck of the deck builder is no target for a pasted revision", () => {
  const own = { deck_id: "chulane" }, built = { deck_id: "pd-0123456789ab" };
  assert.deepEqual(targets([own, built]), [own]);
  assert.deepEqual(targets(undefined), []);
});
