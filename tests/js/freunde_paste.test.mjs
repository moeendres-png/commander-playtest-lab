// Unit tests for freunde.js inline DBS deck paste helpers (FriendsPaste).
import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const STATIC = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../src/commander_lab/studio/static"
);
const FriendsPaste = require(path.join(STATIC, "freunde.js"));

test("summarizeCheck formats ready-to-play and problem states in EN and DE", () => {
  const okCheck = {
    ok: true,
    count: 100,
    name: "Chulane, Teller of Tales",
    commanders: ["Chulane, Teller of Tales"],
    problems: [],
    ignored: 2
  };
  const en = FriendsPaste.summarizeCheck(okCheck, false);
  assert.equal(en.ok, true);
  assert.match(en.headline, /Ready to play/);
  assert.match(en.headline, /100 \/ 100 cards/);
  assert.match(en.ignoredNote, /2 sideboard\/maybeboard/);

  const de = FriendsPaste.summarizeCheck(okCheck, true);
  assert.match(de.headline, /Spielbereit/);
  assert.match(de.headline, /100 \/ 100 Karten/);
  assert.match(de.ignoredNote, /2 Sideboard/);

  const badCheck = {
    ok: false,
    count: 99,
    name: "Deck",
    commanders: [],
    ignored: 0,
    problems: [
      { kind: "commander", card: null, message: "Kein Commander.", message_en: "No commander chosen.", candidates: ["Chulane, Teller of Tales"] },
      { kind: "unsupported", card: "Shai-Hulud", message: "Shai-Hulud nicht unterstützt.", message_en: "Shai-Hulud is not supported." }
    ]
  };
  const badEn = FriendsPaste.summarizeCheck(badCheck, false);
  assert.equal(badEn.ok, false);
  assert.deepEqual(badEn.unsupported, ["Shai-Hulud"]);
  assert.deepEqual(badEn.candidates, ["Chulane, Teller of Tales"]);
  assert.deepEqual(badEn.messages, ["No commander chosen.", "Shai-Hulud is not supported."]);
});

test("prependCommander promotes a clicked candidate cleanly without duplicating it", () => {
  const raw = "1 Sol Ring\n1 Chulane, Teller of Tales\n98 Forest\n";
  const next = FriendsPaste.prependCommander(raw, "Chulane, Teller of Tales");
  assert.equal(next, "Commander\n1 Chulane, Teller of Tales\n\nDeck\n1 Sol Ring\n98 Forest\n");

  const decorated = "1 Sol Ring\n1 Chulane, Teller of Tales (ELD) 326 *F*\n98 Forest\n";
  const nextDecorated = FriendsPaste.prependCommander(decorated, "Chulane, Teller of Tales");
  assert.equal(nextDecorated, "Commander\n1 Chulane, Teller of Tales\n\nDeck\n1 Sol Ring\n98 Forest\n");
});
