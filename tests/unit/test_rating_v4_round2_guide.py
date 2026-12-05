"""The guide of adjustment round 2 (Nachtrag 3, Refs #2108): the guide of round 1 plus rule Q and one
pointer, nothing else; the guides of the earlier rounds stay as they were; the draw without both earlier
draws has the strata the Nachtrag names."""

from __future__ import annotations

import difflib
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
V3 = ROOT / "data/research/chulane_rubric_v3_20261123"
SCRIPTS = V4 / "scripts"
NACHTRAG3 = ROOT / "docs/analysis-reports/rating_v4_plan_nachtrag3_20261205.md"
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

GUIDE_R0_SHA256 = "8b9602b66173825c81c4c0c3113b8e2b8fedb2da10974fbb70da4dd014304bca"
GUIDE_R1_SHA256 = "73e4a112b89dc607e033762f32e0675b06f50fdc6d86d896a4352a8890323c8d"
EVALUATOR_SHA256 = "5e102c532bf604f874d10673fb213267b9770da5d18f377064153d2a1db363a3"
BANNED = (
    "staple",
    "popular",
    "played in",
    "most strong lists",
    "nearly always",
    "best-in",
    "edhrec",
)
HINTS = re.compile(
    r"other raters?|another rater|raters have|you are rater|checked later|checked against|"
    r"\bpilots?\b|\bpanel\b|\bretest\b|\bchunks?\b|left out of your tables|"
    r"hidden anchor|\bstudy\b|\bthresholds?\b|\brounds?\b|\bearlier version\b",
    re.IGNORECASE,
)
POINTER = " A requirement on a target or a condition is rated by rule Q."


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


gd = _load("build_guide_v4_round2_test", SCRIPTS / "build_guide_v4.py")
sp = _load("select_pilot_v4_round2_test", SCRIPTS / "select_pilot_v4.py")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def guide1() -> str:
    return (V4 / "GUIDE_v4_r1.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def guide2() -> str:
    return (V4 / "GUIDE_v4_r2.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def anchors() -> dict[str, Any]:
    return json.loads((V4 / "anchors_v4.json").read_text(encoding="utf-8"))


def _q_section(guide: str) -> str:
    return guide.split("### Q. ")[1].split("## Named failure modes")[0]


def test_the_guide_of_round_r2_is_byte_identical_to_its_rendering(guide2: str) -> None:
    body, target = gd.round_paths("r2")
    assert target.name == "GUIDE_v4_r2.md" and body.name == "guide_v4_body_r2.md"
    assert gd.render_guide(body=body).encode("utf-8") == target.read_bytes()
    assert gd.main(["--round", "r2", "--check"]) == 0


def test_the_earlier_guides_are_untouched() -> None:
    assert _sha(V4 / "GUIDE_v4.md") == GUIDE_R0_SHA256
    assert _sha(V4 / "GUIDE_v4_r1.md") == GUIDE_R1_SHA256
    assert _sha(ROOT / "scripts/analysis/rating_v4_eval.py") == EVALUATOR_SHA256


def test_round_r2_adds_only_rule_q_and_one_pointer(guide1: str, guide2: str) -> None:
    head1, tables1 = guide1.split("#### Spells", 1)
    head2, tables2 = guide2.split("#### Spells", 1)
    assert tables1 == tables2  # same anchors, same strike list, same values
    lines1, lines2 = head1.splitlines(), head2.splitlines()
    ops = [
        op
        for op in difflib.SequenceMatcher(a=lines1, b=lines2, autojunk=False).get_opcodes()
        if op[0] != "equal"
    ]
    assert [op[0] for op in ops] == ["replace", "insert"], ops  # the pointer line, then rule Q
    replace, insert = ops
    assert replace[2] - replace[1] == 1 and replace[4] - replace[3] == 1
    old_line, new_line = lines1[replace[1]], lines2[replace[3]]
    assert old_line.endswith("(rule A2).") and new_line == old_line + POINTER
    block = lines2[insert[3] : insert[4]]
    assert block[0] == "### Q. Targets and conditions in R"
    assert "\n".join(block[:-1] if block[-1] == "" else block).count("- **Q") == 3
    for rule in ("Q1", "Q2", "Q3"):
        assert f"**{rule} " in head2 and f"**{rule} " not in head1, rule


def test_no_pool_card_name_in_the_round_guide_outside_the_anchor_tables(guide2: str) -> None:
    rows = [
        json.loads(x) for x in (V3 / "facts_v2.jsonl").read_text(encoding="utf-8").splitlines() if x
    ]
    assert len(rows) == 922
    names = sorted(r["name"] for r in rows)
    head = guide2.split("## Anchors")[0]
    assert gd.whole_word_hits(head, names) == []
    anchor_names = set(json.loads((V4 / "anchors_v4.json").read_text("utf-8"))["rows"])
    tables = "#### Spells" + guide2.split("#### Spells", 1)[1]
    stray = gd.whole_word_hits(tables, [n for n in names if n not in anchor_names])
    assert stray == [], stray


def test_the_round_guide_hints_no_design_and_uses_no_banned_word(guide2: str) -> None:
    low = " ".join(guide2.lower().split())
    assert "never refer to an earlier rating" in low
    assert "never use, look up or guess how often a card is played" in low
    assert HINTS.findall(guide2) == []
    q = _q_section(guide2).lower()
    assert not any(w in q for w in BANNED)


def test_rule_q_ranges_agree_with_the_anchor_values(anchors: dict[str, Any], guide2: str) -> None:
    def value(card: str) -> int:
        rows = [r for r in anchors["spell"]["R"] if r["card"] == card]
        assert len(rows) == 1, card
        return int(rows[0]["value"])

    q = _q_section(guide2)
    # Q1: the visible removal reference is at 100, a counterspell and a card that needs a permanent at 75
    assert value("Path to Exile") == 100 and "R 75 to 100" in q and "R 55 to 80" in q
    assert value("Counterspell") == 75 and "R 65 to 80" in q  # a counter sits around its reference
    assert value("Kor Skyfisher") == 75
    # Q2 and Q3: the trick reference is at 25, the floor of both ranges
    assert value("Giant Growth") == 25 and "R 25 to 50" in q and "R 25 to 45" in q
    assert "up to 55" in q


def test_rule_q_restates_no_hidden_anchor_value(anchors: dict[str, Any], guide2: str) -> None:
    """The anchors in the scope of Q that a chunk hides are Swords to Plowshares (R 100) and Sleep (R 30):
    the guide of the chunk that holds the card leaves its row out. Q1 names the visible 100 only and
    excludes a one-turn hold on one opponent, so neither value of a hidden row is restated."""
    q = _q_section(guide2)
    assert "R 30" not in q and "Sleep" not in q and "Swords" not in q
    assert "only holds back one opponent for a turn is not an answer" in q
    sleep = [r for r in anchors["spell"]["R"] if r["card"] == "Sleep"]
    assert sleep and int(sleep[0]["value"]) == 30
    assert "Path to Exile: never a bad draw" in guide2  # the visible removal reference at 100


def test_nachtrag3_states_what_the_guide_says(guide2: str) -> None:
    text = NACHTRAG3.read_text(encoding="utf-8")
    assert EVALUATOR_SHA256 in text
    for rng in (
        "R 75 bis 100",
        "R 65 bis 80",
        "R 55 bis 80",
        "R 25 bis 50",
        "R 25 bis 45",
        "bis 55",
    ):
        assert rng in text, rng
    q = _q_section(guide2)
    for rng in ("R 75 to 100", "R 65 to 80", "R 55 to 80", "R 25 to 50", "R 25 to 45", "up to 55"):
        assert rng in q, rng
    assert "Anpassungsrunde 1 von höchstens 2 verbraucht" in text
    assert (
        "Anpassungsrunde 2 verbraucht und als „nicht erfüllt“" in text
    )  # restart plus a failed gate
    assert "or this table" not in q  # rule A2 is not widened to the opponents' side
    assert "jeder Neustart durch die Infrastruktur" in text
    assert (
        re.search(r"claude|opus|sonnet|haiku|anthropic|gemini|gpt|moritz", text, re.IGNORECASE)
        is None
    )


def test_the_draw_without_both_earlier_draws_has_the_strata_the_nachtrag_names() -> None:
    first = json.loads((V4 / "pilot/pilot_draw_v4.json").read_text(encoding="utf-8"))
    second = json.loads((V4 / "pilot/r1/pilot_draw_v4_r1.json").read_text(encoding="utf-8"))
    used = {c["oracle_id"] for c in first["cards"]} | {c["oracle_id"] for c in second["cards"]}
    assert len(used) == 180
    classes = json.loads((V4 / "pilot_classes_v4.json").read_text(encoding="utf-8"))
    fresh = sp.draw(classes, 4242, used)  # a throwaway seed: only the strata sizes are read
    ids = {c["oracle_id"] for c in fresh["cards"]}
    assert len(ids) == 90 and ids & used == set()
    sizes = {k: len(v) for k, v in fresh["strata"].items()}
    assert sizes["FM2"] == 0 and sizes["zwillinge"] == 0
    assert sizes["FM1"] == 8 and sizes["FM3"] == 2 and sizes["kontrolle"] == 20
    assert sizes["laender"] == 10 and sizes["schwer"] == 22
    assert fresh["ausgeschlossen_n"] == 180 and fresh["aufgefuellt_aus_schwer"] == 14
