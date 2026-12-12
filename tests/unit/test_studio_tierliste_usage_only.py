"""Active tier-list surfaces show counted usage only (Refs #2123).

No tier letter, strength index, role rank, tier filter/chips or strength
settings may be shown or take effect -- including through a restored legacy
filter preset, a remembered strength setting, or a remembered sort key.
Descriptive usage is n/N with its source/cohort/date where the payload has
them, and honestly unknown where it does not.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _js() -> str:
    return (STATIC / "tierliste.js").read_text(encoding="utf-8")


def _html() -> str:
    return (STATIC / "tierliste.html").read_text(encoding="utf-8")


def test_no_active_tier_or_strength_surface() -> None:
    js, html = _js(), _html()
    for token in (
        "tierBadge",
        "previewTierSummary",
        "strengthBox",
        "strengthDetail",
        "strengthCell",
        "roleRank",
        "functionRankCell",
        "rankBand",
        "indexShares",
        "state.strength.tiers",
        "tier_counts",
        "role_ranks",
        "Stärke-Index",
        "Strength Index",
        "data-rank-group",
        "rank-group-toggle",
        "strength-settings",
        "s-preset",
        "rememberedStrength",
        "rememberStrength",
        "studio.strength.settings",
        "cfg.tiers",
        "tiers: [...state.strength.tiers]",
    ):
        assert token not in js, token
        assert token not in html, token
    # The descriptive replacements exist and are wired into hover/detail/summary.
    for token in (
        "function previewUsageSummary(card)",
        "previewUsageSummary(card)",
        "function usageBox(card)",
        "usageBox(card)",
        "function renderStrengthSummary()",
    ):
        assert token in js, token


def test_legacy_sort_and_filter_preset_cannot_take_effect() -> None:
    js = _js()
    sorts = js[js.index("const SORTS = [") : js.index("];", js.index("const SORTS = ["))]
    for gone in ('"strength"', '"confidence"', '"rolerank"'):
        assert gone not in sorts, gone
    # A remembered sort key is restored only if it is still a sort option:
    # legacy strength/percentile/role-rank keys fall back to the default.
    assert "SORTS.some((item) => item[0] === savedSort)" in js
    assert "savedSort.startsWith(PERCENTILE_SORT)" not in js
    assert 'key === "strength"' not in js
    assert 'key === "rolerank"' not in js
    assert 'key === "confidence"' not in js


def test_hover_shows_counted_usage_with_source_or_unknown() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = _js()
    block = js[js.index("function usageCounts(item)") : js.index("function hideRowPreview()")]
    script = (
        """
const tierCopy = (en, de) => en;
const nf = (v) => String(v);
const StudioUI = { pct: (v, d) => `${(100 * v).toFixed(d)} %` };
const layer = (card, name) => card.layers[name];
let state;
const strengthItem = (card) => state.strength.map.get(card.card_id) || null;
"""
        + block
        + """
const counted = { card_id: "a", tier: "S", index: 91.2, components: [
  { component: "deck_universe", numerator: 30, denominator: 120 }] };
const unknownCard = { card_id: "b", tier: "U", index: null, components: [] };
state = { view: "commander",
  strength: { status: "ready", map: new Map([["a", counted], ["b", unknownCard]]),
    result: { universe: { profile: "pool-x", snapshot_id: "2026-12-01" },
              universe_choice: { kind: "profile", profile: "pool-x", denominator: 120 } } },
  universe: { name: "", spread: null } };
const out = {
  counted: previewUsageSummary({ card_id: "a" }),
  unknown: previewUsageSummary({ card_id: "b" }),
  missing: previewUsageSummary({ card_id: "zzz" }),
};
state.view = "global";
out.global = previewUsageSummary({ card_id: "g", layers: { observed_deck: { items: [] } } });
console.log(JSON.stringify(out));
"""
    )
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    out = json.loads(result.stdout)
    assert "30/120" in out["counted"]
    assert "pool-x" in out["counted"] and "2026-12-01" in out["counted"]
    for value in out.values():
        assert "Tier" not in value and "Index" not in value and "91" not in value, value
    assert "unknown" in out["unknown"].lower()
    assert "unknown" in out["missing"].lower()
