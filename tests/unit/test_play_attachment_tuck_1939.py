"""Tests for #1939 (MP-14 Teilform): the attachment tuck renderer grammar.

The pure geometry lives in static/attach_ux.js over a DEFINED attachment model
and is verified here against model fixtures. The bridge frame publishes no
attachments[] and no owner_id today (bridge-schema audit #1933, question 6), so
nothing in production feeds the module: the last test pins that the module is
deliberately NOT wired into partie.js / partie.html yet — wiring is the bridge
follow-up step, and whoever wires it re-hosts that pin.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def _model_fixture() -> dict:
    attach_js = (STATIC / "attach_ux.js").read_text(encoding="utf-8")
    return _run_node(
        f"""
{attach_js}
const viewport = {{ width: 1280, height: 800 }};
const host = {{
  object_id: "host-1", name: "Colossus Hammer Bearer", controller_id: "p0",
  x: 300, y: 200, width: 92, height: 112
}};
const att = (id, name, owner, controller) =>
  ({{ object_id: id, name, owner_id: owner, controller_id: controller }});
const four = [
  att("a1", "Colossus Hammer", "p0", "p0"),
  att("a2", "Shadowspear", "p0", "p0"),
  att("a3", "Lightning Greaves", "p0", "p0"),
  att("a4", "Pacifism", "p1", "p0")
];
const topHost = {{ ...host, y: 10 }};
const rightHost = {{ ...host, x: 1200 }};
const edgeHost = {{ ...host, x: 1250 }};
const out = {{
  peek: StudioAttachUX.PEEK_PX,
  visibleLimit: StudioAttachUX.VISIBLE_NAMES,
  two: StudioAttachUX.attachmentTuckModel(host, four.slice(0, 2), viewport),
  four: StudioAttachUX.attachmentTuckModel(host, four, viewport),
  topFan: StudioAttachUX.attachmentTuckModel(topHost, four, viewport).fan,
  rightFan: StudioAttachUX.attachmentTuckModel(rightHost, four, viewport).fan,
  edgeFan: StudioAttachUX.attachmentTuckModel(edgeHost, four, viewport).fan,
  tinyFan: StudioAttachUX.attachmentTuckModel(
    host, four, {{ width: 200, height: 800 }}
  ).fan,
  foreign: StudioAttachUX.isForeignControlled(att("x", "Aura", "p1", "p0")),
  own: StudioAttachUX.isForeignControlled(att("x", "Aura", "p0", "p0")),
  noOwner: StudioAttachUX.isForeignControlled(
    {{ object_id: "x", name: "Aura", controller_id: "p1" }}
  ),
  empty: StudioAttachUX.attachmentTuckModel(host, [], viewport)
}};
console.log(JSON.stringify(out));
"""
    )


def test_tuck_geometry_peek_and_two_names() -> None:
    out = _model_fixture()
    assert out["peek"] == 18
    assert out["visibleLimit"] == 2
    two = out["two"]
    assert two["total"] == 2
    # Deepest first published: two peeks up-left; the front card one peek.
    assert (two["tucked"][0]["x"], two["tucked"][0]["y"]) == (300 - 36, 200 - 36)
    assert (two["tucked"][1]["x"], two["tucked"][1]["y"]) == (300 - 18, 200 - 18)
    assert two["tucked"][0]["peekPx"] == 18
    assert two["visibleNames"] == ["Colossus Hammer", "Shadowspear"]
    assert two["chip"] is None


def test_chip_counts_exactly_the_hidden_rest() -> None:
    four = _model_fixture()["four"]
    assert four["total"] == 4
    assert four["visibleNames"] == ["Colossus Hammer", "Shadowspear"]
    assert four["overflowCount"] == 2
    assert four["chip"]["label"] == "+2"
    assert four["chip"]["count"] == 2


def test_fan_collision_protection_at_the_edges() -> None:
    out = _model_fixture()
    top = out["topFan"]
    # Host at the top edge: the fan folds down into the viewport, never above it.
    assert top["foldedDown"] is True
    assert top["originY"] == 0
    for card in top["cards"]:
        assert card["y"] >= 0 and card["y"] + 112 <= 800
        assert card["x"] >= 0 and card["x"] + 92 <= 1280
    right = out["rightFan"]
    assert right["direction"] == "left"
    assert right["originX"] >= 0
    assert right["originX"] + right["width"] <= 1280
    # Published order still reads left to right after the flip.
    xs = [c["x"] for c in right["cards"]]
    assert xs == sorted(xs)


def test_fan_fits_viewport_is_position_based() -> None:
    out = _model_fixture()
    # Fully inside: the standard fixture keeps fitsViewport true.
    assert out["four"]["fan"]["fitsViewport"] is True
    # Reviewer probe (#1939): the host tile itself hangs over the right edge
    # (1250 + 92 = 1342 > 1280); the flipped fan aligns with the anchor card's
    # right edge and ends at 1306, so 26 px stay outside although the fan
    # (236 px) is far smaller than the viewport. A size-only fitsViewport
    # would wrongly read true here; the position-based one must say false,
    # and clampedX must report the axis.
    edge = out["edgeFan"]
    assert edge["direction"] == "left"
    assert edge["originX"] + edge["width"] == 1306
    assert edge["fitsViewport"] is False
    assert edge["clampedX"] is True
    # A fan larger than the viewport never fits, however it is placed.
    assert out["tinyFan"]["fitsViewport"] is False
    assert out["tinyFan"]["clampedX"] is True


def test_foreign_control_stripe_needs_owner_and_controller() -> None:
    out = _model_fixture()
    assert out["foreign"] is True
    assert out["own"] is False
    # No published owner_id -> no stripe is ever guessed.
    assert out["noOwner"] is False
    pacifism = out["four"]["fan"]["cards"][3]
    assert pacifism["foreignControlled"] is True
    assert pacifism["ownerBadge"] == "p1"
    hammer = out["four"]["fan"]["cards"][0]
    assert hammer["foreignControlled"] is False
    assert hammer["ownerBadge"] is None


def test_empty_model_is_fail_closed() -> None:
    empty = _model_fixture()["empty"]
    assert empty["total"] == 0
    assert empty["tucked"] == []
    assert empty["chip"] is None
    assert empty["fan"] is None


def test_module_is_deliberately_not_wired_until_the_bridge_publishes_attachments() -> None:
    # Teilform boundary (#1939, audit #1933 Q6): the frame carries no
    # attachments[] / owner_id, so the grammar must not be half-wired into the
    # productive render path. When the bridge publishes the fields and the
    # wiring lands, this pin is re-hosted to assert the wiring instead.
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    assert "StudioAttachUX" not in partie_js
    assert "attach_ux.js" not in partie_html
    module = (STATIC / "attach_ux.js").read_text(encoding="utf-8")
    assert "attachments[]" in module and "owner_id" in module
