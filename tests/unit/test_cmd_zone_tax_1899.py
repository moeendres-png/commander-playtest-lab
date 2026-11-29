"""Tests for #1899: command-zone return prompt — destination-first wording, tax consequence
from the engine-published cast count only, and per-destination-zone return presets."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_JS = REPO_ROOT / "src" / "commander_lab" / "studio" / "static" / "prompts.js"


def _run_node(script: str) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    src = PROMPTS_JS.read_text(encoding="utf-8")
    full = "\n".join(
        [
            src,
            """
const h = (tag, props, ...children) => {
  const kids = [];
  for (const ch of children.flat(Infinity)) {
    if (ch === null || ch === undefined || ch === false) continue;
    kids.push(typeof ch === "object" && ch.tag ? ch : { text: String(ch) });
  }
  return { tag, props: props || {}, children: kids };
};
const flattenText = (node) => {
  if (typeof node === "string") return node;
  if (node && typeof node.text === "string") return node.text;
  if (!node || !Array.isArray(node.children)) return "";
  return node.children.map(flattenText).join("");
};
const collectPips = (node, out = []) => {
  if (!node || typeof node !== "object") return out;
  const cls = node.props && typeof node.props.class === "string" ? node.props.class : "";
  if (cls.includes("mana-pip")) out.push({ cls, text: flattenText(node), title: node.props.title });
  for (const ch of node.children || []) collectPips(ch, out);
  return out;
};
""",
            script,
        ]
    )
    proc = subprocess.run([node, "-e", full], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip())


def _pending(prompt: str, commander_status: object) -> str:
    return json.dumps(
        {
            "decision_class": "choose_use",
            "prompt": prompt,
            "seat": 0,
            "actor_id": "p0",
            "pilot_state": {
                "players": [
                    {"player_id": "p0", "seat": 0},
                    {"player_id": "p1", "seat": 1},
                ],
                "commander_status": commander_status,
            },
        }
    )


def test_prompt_names_destination_commander_and_tax_from_published_casts() -> None:
    pending = _pending(
        "Move Chulane, Teller of Tales to command zone instead of your hand?",
        [
            {
                "owner_id": "p0",
                "name": "Chulane, Teller of Tales",
                "casts_from_command": 2,
                "commander_damage_to_player": [],
            }
        ],
    )
    data = _run_node(
        f"""
const assert = require("assert");
const pending = {pending};
const localized = StudioPrompts.localizePrompt(pending, "choose_use");
assert.ok(localized.startsWith("Chulane, Teller of Tales"), localized);
assert.ok(localized.includes("put into the command zone instead of your hand?"), localized);
assert.ok(localized.indexOf("command zone") < localized.indexOf("your hand"), "destination first: " + localized);
assert.ok(localized.includes("cast from the command zone 2\u00d7 so far"), localized);
assert.ok(localized.includes("+{{2}} more"), localized);
// the published count is a fact; a tax total is never derived from it
assert.ok(!localized.includes("{{4}}"), "derived tax total leaked: " + localized);
const nodes = h("div", {{}}, ...StudioPrompts.renderRichGameText(h, localized));
const pips = collectPips(nodes);
assert.deepStrictEqual(pips.map((p) => p.text), ["2"]);
const info = StudioPrompts.commandZoneReturnInfo(pending);
assert.deepStrictEqual(info, {{
  commanderName: "Chulane, Teller of Tales",
  replacedZone: "hand",
  casts: 2,
}});
console.log(JSON.stringify({{ localized }}));
"""
    )
    assert "Tax sequence" in str(data["localized"])


def test_prompt_omits_count_when_engine_publishes_none() -> None:
    cases = {
        "null_casts": _pending(
            "Move Chulane, Teller of Tales to command zone instead of your graveyard?",
            [
                {
                    "owner_id": "p0",
                    "name": "Chulane, Teller of Tales",
                    "casts_from_command": None,
                    "commander_damage_to_player": [],
                }
            ],
        ),
        "no_status": _pending(
            "Move Chulane, Teller of Tales to command zone instead of your graveyard?",
            None,
        ),
    }
    data = _run_node(
        f"""
const assert = require("assert");
const out = {{}};
for (const [name, pending] of Object.entries({json.dumps(cases)})) {{
  const parsed = JSON.parse(pending);
  const localized = StudioPrompts.localizePrompt(parsed, "choose_use");
  assert.ok(localized.includes("instead of the graveyard?"), name + ": " + localized);
  assert.ok(!localized.includes("so far"), name + " invented a count: " + localized);
  assert.ok(localized.includes("+{{2}} more"), name + ": " + localized);
  out[name] = localized;
}}
// the log/answer path passes only the raw text: name and zone still parse, count stays unknown
const fromText = StudioPrompts.localizePrompt(
  "Move Chulane, Teller of Tales to command zone instead of your graveyard?",
  "choose_use"
);
assert.ok(fromText.includes("Chulane, Teller of Tales"), fromText);
assert.ok(!fromText.includes("so far"), fromText);
console.log(JSON.stringify(out));
"""
    )
    assert set(data) == {"null_casts", "no_status"}


def test_prompt_never_attributes_another_players_casts() -> None:
    # The actor (p0) has no commander_status entry; the only entry belongs to
    # p1. The count must stay unknown — never borrow another player's casts.
    pending = _pending(
        "Move your commander to command zone instead of your hand?",
        [
            {
                "owner_id": "p1",
                "name": "Foreign Commander",
                "casts_from_command": 4,
                "commander_damage_to_player": [],
            }
        ],
    )
    data = _run_node(
        f"""
const assert = require("assert");
const pending = {pending};
const info = StudioPrompts.commandZoneReturnInfo(pending);
assert.strictEqual(info.casts, null);
const localized = StudioPrompts.localizePrompt(pending, "choose_use");
assert.ok(!localized.includes("4"), "foreign cast count leaked: " + localized);
assert.ok(!localized.includes("so far"), localized);
console.log(JSON.stringify({{ localized }}));
"""
    )
    assert "command zone" in str(data["localized"])


def test_prompt_partner_commanders_pick_the_named_casts() -> None:
    status = [
        {
            "owner_id": "p0",
            "name": "Thrasios, Triton Hero",
            "casts_from_command": 1,
            "commander_damage_to_player": [],
        },
        {
            "owner_id": "p0",
            "name": "Tymna the Weaver",
            "casts_from_command": 3,
            "commander_damage_to_player": [],
        },
    ]
    named = _pending("Move Tymna the Weaver to command zone instead of your library?", status)
    unnamed = _pending("Put commander into the command zone instead of your library?", status)
    data = _run_node(
        f"""
const assert = require("assert");
const named = StudioPrompts.localizePrompt({named}, "choose_use");
assert.ok(named.includes("instead of the library?"), named);
assert.ok(named.includes("cast from the command zone 3\u00d7 so far"), named);
const unnamed = StudioPrompts.localizePrompt({unnamed}, "choose_use");
assert.ok(unnamed.startsWith("Your commander"), unnamed);
assert.ok(!unnamed.includes("so far"), "ambiguous partner count must stay unknown: " + unnamed);
console.log(JSON.stringify({{ named, unnamed }}));
"""
    )
    assert "Tymna" in str(data["named"])


def test_prompt_zone_phrasings_and_old_engine_wording() -> None:
    data = _run_node(
        """
const assert = require("assert");
const cases = [
  ["Move Koma, Cosmos Serpent to command zone instead of your graveyard?",
   "Koma, Cosmos Serpent put into the command zone instead of the graveyard?"],
  ["Move Koma, Cosmos Serpent to command zone instead of exile?",
   "Koma, Cosmos Serpent put into the command zone instead of exile?"],
  ["Put commander into the command zone instead of your hand?",
   "Your commander put into the command zone instead of your hand?"],
  ["Put commander into the command zone?",
   "Your commander put into the command zone?"],
  ["Move your commander to the command zone instead of your exile?",
   "Your commander put into the command zone instead of exile?"],
];
for (const [raw, expectedStart] of cases) {
  const localized = StudioPrompts.localizePrompt(raw, "choose_use");
  assert.ok(localized.startsWith(expectedStart), raw + " -> " + localized);
  assert.ok(localized.includes("Tax sequence:"), localized);
}
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_other_choose_use_prompts_unchanged() -> None:
    data = _run_node(
        """
const assert = require("assert");
assert.strictEqual(
  StudioPrompts.localizePrompt("Do you want to draw a card?", "choose_use"),
  "Would you like to use this effect? (Do you want to draw a card)"
);
assert.strictEqual(
  StudioPrompts.localizePrompt("Select target", "target"),
  "Choose a legal target for this spell or ability."
);
assert.strictEqual(StudioPrompts.commandZoneReturnInfo("Do you want to draw a card?"), null);
assert.strictEqual(StudioPrompts.commandZonePresetChoice("Do you want to draw a card?"), null);
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_presets_default_to_ask_and_roundtrip_per_zone() -> None:
    data = _run_node(
        """
const assert = require("assert");
const store = new Map();
global.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => { store.set(k, String(v)); },
};
const graveyardPrompt = "Move Koma, Cosmos Serpent to command zone instead of your graveyard?";
const handPrompt = "Move Koma, Cosmos Serpent to command zone instead of your hand?";
// default: always ask, for every destination zone
assert.deepStrictEqual(StudioPrompts.loadCommandZonePresets(), {
  graveyard: "ask", exile: "ask", hand: "ask", library: "ask",
});
assert.strictEqual(StudioPrompts.commandZonePresetChoice(graveyardPrompt), null);
// presets are per destination zone and survive a reload of the stored value
assert.strictEqual(StudioPrompts.setCommandZonePreset("graveyard", "command_zone"), true);
assert.strictEqual(StudioPrompts.setCommandZonePreset("hand", "destination"), true);
assert.strictEqual(StudioPrompts.commandZonePreset("graveyard"), "command_zone");
assert.strictEqual(StudioPrompts.commandZonePreset("exile"), "ask");
assert.strictEqual(StudioPrompts.commandZonePresetChoice(graveyardPrompt), "command_zone");
assert.strictEqual(StudioPrompts.commandZonePresetChoice(handPrompt), "destination");
// invalid zone or value is rejected and changes nothing
assert.strictEqual(StudioPrompts.setCommandZonePreset("battlefield", "command_zone"), false);
assert.strictEqual(StudioPrompts.setCommandZonePreset("graveyard", "always"), false);
assert.strictEqual(StudioPrompts.commandZonePreset("graveyard"), "command_zone");
assert.strictEqual(StudioPrompts.commandZonePreset("nowhere"), "ask");
// a prompt without a named destination zone never resolves to a preset
assert.strictEqual(
  StudioPrompts.commandZonePresetChoice("Put commander into the command zone?"),
  null
);
// a corrupt stored value falls back to always asking instead of breaking the prompt
store.set("studio.play.commandZonePresets", "{not json");
assert.strictEqual(StudioPrompts.commandZonePreset("graveyard"), "ask");
console.log(JSON.stringify({ stored: store.get("studio.play.commandZonePresets") || null }));
"""
    )
    assert data["stored"] == "{not json"  # the corrupt write stands; reads fall back to "ask"
