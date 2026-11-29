"""Unit tests and static/authority checks for #1819 (fanned hand, hover, unified card zoom)
and #1820 (engine-derived hand playability, 4 German block-reason classes, mana preview & Undo).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"
HAND_UX_JS = STATIC_DIR / "hand_ux.js"
PROMPTS_JS = STATIC_DIR / "prompts.js"
PARTIE_JS = STATIC_DIR / "partie.js"
PARTIE_HTML = STATIC_DIR / "partie.html"
PARTIE_CSS = STATIC_DIR / "partie.css"


def _run_node(script: str) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    src = "\n".join(
        [
            PROMPTS_JS.read_text(encoding="utf-8"),
            HAND_UX_JS.read_text(encoding="utf-8"),
            script,
        ]
    )
    proc = subprocess.run(
        [node, "-"],
        input=src,
        check=False,
        capture_output=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else {}


def test_engine_authority_negative_control_and_four_block_reason_classes() -> None:
    """Frontend NEVER marks a hand card playable unless XMage offered it in legal_options.
    And blocked cards explicitly distinguish mana, phase, land_drop, and target_or_condition.
    """
    data = _run_node(
        """
const assert = require("assert");
const facts = {
  "Forest": { name: "Forest", type_line: "Basic Land — Forest", mana_cost: "", oracle_text: "" },
  "Island": { name: "Island", type_line: "Basic Land — Island", mana_cost: "", oracle_text: "" },
  "Sol Ring": { name: "Sol Ring", type_line: "Artifact", mana_cost: "{1}", oracle_text: "{T}: Add {C}{C}." },
  "Counterspell": { name: "Counterspell", type_line: "Instant", mana_cost: "{U}{U}", oracle_text: "Counter target spell." },
  "Cultivate": { name: "Cultivate", type_line: "Sorcery", mana_cost: "{2}{G}", oracle_text: "Search your library..." },
  "Swords to Plowshares": { name: "Swords to Plowshares", type_line: "Instant", mana_cost: "{W}", oracle_text: "Exile target creature." }
};

const player0 = {
  seat: 0,
  mana_pool: {},
  battlefield: [
    { object_id: "obj_plains", name: "Plains", tapped: false },
    { object_id: "obj_forest", name: "Forest", tapped: false }
  ]
};
facts["Plains"] = { name: "Plains", type_line: "Basic Land — Plains", mana_cost: "", oracle_text: "" };

const mainFrame = {
  turn: 3,
  phase: "precombat_main",
  step: "precombat_main",
  active_seat: 0,
  seat: 0,
  stack: [],
  players: [player0]
};

// Case 1: Uses real XMage bridge schema (metadata.source_object_id) and ignores graveyard casts on name fallback.
const hand = ["Sol Ring", "Forest", "Counterspell", "Cultivate", "Swords to Plowshares"];
const handIds = ["h_sol", "h_forest", "h_counter", "h_cultivate", "h_swords"];
const decisionMain = {
  decision_id: "dec_1",
  seat: 0,
  decision_class: "priority",
  legal_options: [
    { option_id: "opt_sol", option_type: "cast_spell", metadata: { source_object_id: "h_sol", zone: "HAND" }, label: "Sol Ring — Cast Sol Ring" },
    { option_id: "opt_gy_cultivate", option_type: "cast_spell", metadata: { zone: "GRAVEYARD" }, label: "Cultivate — Cast Cultivate from graveyard" },
    { option_id: "opt_pass", option_type: "pass_priority", label: "Pass Priority" }
  ]
};

const classifiedMain = StudioHandUX.classifyHandCards(hand, handIds, {
  pendingDecision: decisionMain,
  frame: mainFrame,
  handSeat: 0,
  humanSeats: [0],
  facts,
  lastOwnPriority: null
});

const byName = Object.fromEntries(classifiedMain.map((c) => [c.name, c]));
assert.strictEqual(byName["Sol Ring"].status, "playable");
assert.strictEqual(byName["Sol Ring"].primaryOptionId, "opt_sol");
assert.strictEqual(byName["Forest"].status, "blocked");
assert.strictEqual(byName["Forest"].reasonClass, "land_drop");
assert.strictEqual(byName["Counterspell"].status, "blocked");
assert.strictEqual(byName["Counterspell"].reasonClass, "mana");
assert.ok(byName["Counterspell"].reasonText.includes("{U}"), byName["Counterspell"].reasonText);
// Graveyard cast must NOT mark hand Cultivate playable
assert.strictEqual(byName["Cultivate"].status, "blocked");
assert.strictEqual(byName["Cultivate"].reasonClass, "mana");
assert.strictEqual(byName["Swords to Plowshares"].status, "blocked");
assert.strictEqual(byName["Swords to Plowshares"].reasonClass, "target_or_condition");

// Case 2: Phase block outside main phase AND in opponent main phase
const oppMainFrame = { ...mainFrame, active_seat: 1 };
const oppClassified = StudioHandUX.classifyHandCards(["Forest", "Cultivate"], ["h_forest", "h_cultivate"], {
  pendingDecision: { decision_id: "dec_opp", seat: 0, decision_class: "priority", legal_options: [{ option_id: "p", option_type: "pass_priority" }] },
  frame: oppMainFrame,
  handSeat: 0,
  humanSeats: [0],
  facts
});
assert.strictEqual(oppClassified[0].reasonClass, "phase");
assert.strictEqual(oppClassified[1].reasonClass, "phase");

// Negative control: even with abundant mana and main phase, if legal_options omits Cultivate,
// status MUST NOT be playable!
const richPlayer = {
  seat: 0,
  mana_pool: { green: 5 },
  battlefield: []
};
const richDecisionEmpty = { decision_id: "dec_empty", seat: 0, decision_class: "priority", legal_options: [{ option_id: "p", option_type: "pass_priority" }] };
const richClassified = StudioHandUX.classifyHandCards(["Cultivate"], ["h_cultivate"], {
  pendingDecision: richDecisionEmpty,
  frame: { ...mainFrame, players: [richPlayer] },
  handSeat: 0,
  humanSeats: [0],
  facts
});
assert.notStrictEqual(richClassified[0].status, "playable");

// Case 3: Persistent playability indicator in own main phase outside active priority prompt ONLY when stack matches
const restingMain = StudioHandUX.classifyHandCards(["Sol Ring", "Counterspell"], ["h_sol", "h_counter"], {
  pendingDecision: null,
  frame: mainFrame,
  handSeat: 0,
  humanSeats: [0],
  facts,
  lastOwnPriority: { seat: 0, turn: 3, step: "precombat_main", stackCount: 0, legal_options: decisionMain.legal_options }
});
assert.strictEqual(restingMain[0].status, "playable");
assert.strictEqual(restingMain[1].status, "blocked");

// Stack changed (spell on stack): sorcery snapshot must NOT remain playable
const staleStack = StudioHandUX.classifyHandCards(["Sol Ring"], ["h_sol"], {
  pendingDecision: null,
  frame: { ...mainFrame, stack: ["Lightning Bolt"] },
  handSeat: 0,
  humanSeats: [0],
  facts,
  lastOwnPriority: { seat: 0, turn: 3, step: "precombat_main", stackCount: 0, legal_options: decisionMain.legal_options }
});
assert.notStrictEqual(staleStack[0].status, "playable");

console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_mana_preview_auto_pay_and_undo_keep_stage() -> None:
    """Mana preview highlights matching untapped sources; Auto-Pay chooses ONLY from engine legal_options
    and fails closed when no offered source fits; Undo exposes cancel_mana_payment.
    """
    data = _run_node(
        """
const assert = require("assert");
const facts = {
  "Forest": { type_line: "Basic Land — Forest", mana_cost: "", oracle_text: "" },
  "Island": { type_line: "Basic Land — Island", mana_cost: "", oracle_text: "" },
  "Cultivate": { type_line: "Sorcery", mana_cost: "{2}{G}", oracle_text: "" }
};
const player = {
  seat: 0,
  mana_pool: { colorless: 1 },
  battlefield: [
    { object_id: "b_forest", name: "Forest", tapped: false },
    { object_id: "b_island", name: "Island", tapped: false },
    { object_id: "b_tapped", name: "Forest", tapped: true }
  ]
};
const preview = StudioHandUX.buildManaPreview("Cultivate", facts["Cultivate"], player, null, facts);
assert.strictEqual(preview.canCoverApprox, true);
assert.deepStrictEqual(preview.sourceObjectIds, ["b_forest", "b_island"]);
assert.ok(preview.poolSummary.includes("{C}"), preview.poolSummary);

const manaDecision = {
  decision_id: "mp_1",
  decision_class: "mana_payment",
  legal_options: [
    { option_id: "opt_pool", option_type: "mana_pool", metadata: { advances_payment: true, color: "C" }, label: "Spend colorless mana from pool" },
    { option_id: "opt_forest", option_type: "mana_ability", metadata: { source_object_id: "b_forest" }, label: "Tap Forest" },
    { option_id: "opt_cancel", option_type: "cancel_mana_payment", label: "Cancel" }
  ]
};
assert.strictEqual(StudioHandUX.nextAutoPayOptionId(manaDecision, preview.sourceObjectIds), "opt_pool");

// Ambiguous multiple mana_pool choices -> fail closed (null)
const ambiguousPool = {
  decision_id: "mp_ambig_pool",
  decision_class: "mana_payment",
  legal_options: [
    { option_id: "opt_pool_u", option_type: "mana_pool", metadata: { advances_payment: true, color: "U" } },
    { option_id: "opt_pool_g", option_type: "mana_pool", metadata: { advances_payment: true, color: "G" } },
    { option_id: "opt_cancel", option_type: "cancel_mana_payment" }
  ]
};
assert.strictEqual(StudioHandUX.nextAutoPayOptionId(ambiguousPool, preview.sourceObjectIds), null);

const noPoolDecision = {
  decision_id: "mp_2",
  decision_class: "mana_payment",
  legal_options: [
    { option_id: "opt_forest", option_type: "mana_ability", metadata: { source_object_id: "b_forest" }, label: "Tap Forest" },
    { option_id: "opt_cancel", option_type: "cancel_mana_payment", label: "Cancel" }
  ]
};
assert.strictEqual(StudioHandUX.nextAutoPayOptionId(noPoolDecision, preview.sourceObjectIds), "opt_forest");

// Dual-land ambiguity (2 options sharing same planned source_object_id) -> fail closed (null)
const dualLandDecision = {
  decision_id: "mp_dual",
  decision_class: "mana_payment",
  legal_options: [
    { option_id: "opt_g", option_type: "mana_ability", metadata: { source_object_id: "b_forest" }, label: "Add {G}" },
    { option_id: "opt_u", option_type: "mana_ability", metadata: { source_object_id: "b_forest" }, label: "Add {U}" }
  ]
};
assert.strictEqual(StudioHandUX.nextAutoPayOptionId(dualLandDecision, preview.sourceObjectIds), null);

// Fail-closed: if planned sources don't match any offered mana_ability, returns null instead of guessing!
assert.strictEqual(StudioHandUX.nextAutoPayOptionId(noPoolDecision, ["b_other"]), null);

const cancelOpt = StudioHandUX.findCancelManaOption(manaDecision);
assert.ok(cancelOpt && cancelOpt.option_id === "opt_cancel");
assert.strictEqual(
  StudioHandUX.findCancelManaOption({
    decision_class: "mana_payment",
    legal_options: [{ option_id: "x", option_type: "mana_ability", label: "Cancel lookalike" }]
  }),
  null
);
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_hand_strip_overflow_portal_and_static_guards() -> None:
    """Fixed-width hands share space to a 56 px strip, then scroll with a single stable portal."""
    data = _run_node(
        """
const assert = require("assert");
const seven = StudioHandUX.handDensity(7, 500, 128);
assert.strictEqual(seven.strip, 62);
assert.strictEqual(seven.overflow, false);
for (const count of [15, 25]) {
  const geometry = StudioHandUX.handDensity(count, 500, 128);
  assert.strictEqual(geometry.cardWidth, 128);
  assert.strictEqual(geometry.strip, 56);
  assert.strictEqual(geometry.overflow, true);
}
const fitted = StudioHandUX.handDensity(15, 1100, 128);
assert.ok(fitted.strip > 56 && fitted.strip < 128);
assert.strictEqual(fitted.overflow, false);
assert.deepStrictEqual(StudioHandUX.handHiddenCounts(StudioHandUX.handDensity(25, 500, 128), 500, 0).right, 16);
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True

    html = PARTIE_HTML.read_text(encoding="utf-8")
    js = PARTIE_JS.read_text(encoding="utf-8")
    hand_js = HAND_UX_JS.read_text(encoding="utf-8")
    css = PARTIE_CSS.read_text(encoding="utf-8")

    assert 'id="hand-dock"' in html
    assert 'id="mana-stage-bar"' in html
    assert 'src="hand_ux.js"' in html
    assert 'id="preview-info"' in html
    assert "style=" not in html
    assert "style=" not in hand_js
    assert "style=" not in js

    # Unified zoom wired across Hand, Board, Stack, Log
    for fn_call in (
        "showCardZoom",
        "bindCardZoom",
        "handCardTile",
        "renderHandDock",
        "triggerCancelManaPayment",
    ):
        assert fn_call in js, fn_call
    assert "hover(mainBtn" not in js
    assert "bindHandScrolling(handEl" in js
    assert "bindHandHover(handEl" in js
    assert "data-object-id" in js
    assert "onHandCardActivate(info, atLiveTail)" in js
    for rule in (
        ".hand-dock",
        ".cards.hand-fan",
        ".hand-card",
        ".hand-overflow",
        ".hand-scroll-controls",
        ".hand-hover-portal",
        ".card-zoom-modal",
        ".mana-stage-bar",
    ):
        assert rule in css, rule

    # Value pins (#1897 review): the visible hover enlargement is the product of the
    # CSS transform on the portal rule and the JS positioning around HAND_HOVER_SCALE;
    # pin the CSS value on the portal rule itself, not any scale(1.4) occurrence.
    portal_rule = re.search(r"\.hand-hover-portal\{([^}]*)\}", css)
    assert portal_rule is not None
    assert "transform:scale(1.4)" in portal_rule.group(1)
    assert "HAND_HOVER_SCALE = 1.4" in hand_js
    # The hand/portal reduced-motion rule lives in partie.css (the foundation test
    # pins the media query only in base.css); pin it here on its own block.
    reduced_blocks = re.findall(r"@media \(prefers-reduced-motion:reduce\)\{([^}]*)\}", css)
    assert any(
        ".hand-hover-portal" in block and "transition:none" in block for block in reduced_blocks
    )
