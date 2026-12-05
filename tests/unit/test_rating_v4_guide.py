"""Guide v4 (plan v4 section 4, Refs #2108): content list, anchor tables, blindness of the text.

Every test either re-derives a figure from committed files or mutates a copy. The guide is rendered
from ``guide_v4_body.md``, ``deck_context_v4.md`` and ``anchors_v4.json``; ``GUIDE_v4.md`` must be
byte-identical to that rendering.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
# a criterion letter followed (within a short stretch) by a numeric range or bound
FM_RANGE = re.compile(
    r"\b[EFTRKN]\b[^.|]{0,24}?(?:\d+ to \d+|at most \d+|at least \d+|at \d+ or more|about \d+)"
)

V3 = ROOT / "data/research/chulane_rubric_v3_20261123"
SCRIPTS = V4 / "scripts"
BANNED = (
    "staple",
    "popular",
    "played in",
    "most strong lists",
    "nearly always",
    "best-in",
    "edhrec",
)


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


gd = _load("build_guide_v4_under_test", SCRIPTS / "build_guide_v4.py")
dc = _load("build_deck_context_v4_under_test", SCRIPTS / "build_deck_context_v4.py")
sys.path.insert(0, str(ROOT / "scripts/analysis"))
ev = _load("rating_v4_eval_for_guide_tests", ROOT / "scripts/analysis/rating_v4_eval.py")


@pytest.fixture(scope="module")
def guide() -> str:
    return (V4 / "GUIDE_v4.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def head(guide: str) -> str:
    return guide.split("## Anchors")[0]


@pytest.fixture(scope="module")
def anchors() -> dict:
    return json.loads((V4 / "anchors_v4.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def facts() -> dict[str, dict]:
    rows = [
        json.loads(x) for x in (V3 / "facts_v2.jsonl").read_text(encoding="utf-8").splitlines() if x
    ]
    assert len(rows) == 922
    return {r["name"]: r for r in rows}


# ---------------------------------------------------------------- reproducibility


def test_guide_is_byte_identical_to_its_rendering(guide: str) -> None:
    assert gd.render_guide().encode("utf-8") == (V4 / "GUIDE_v4.md").read_bytes()
    assert gd.main(["--check"]) == 0


def test_deck_context_files_are_byte_identical_to_their_rebuild() -> None:
    js, md = dc.build()
    assert js == (V4 / "deck_context_v4.json").read_bytes()
    assert md == (V4 / "deck_context_v4.md").read_bytes()
    assert dc.main(["--check"]) == 0


def test_deck_context_holds_counts_only_and_they_add_up() -> None:
    counts = json.loads((V4 / "deck_context_v4.json").read_text(encoding="utf-8"))["counts"]
    assert counts["cards_besides_commander"] == 99
    assert counts["lands"] + counts["nonland_cards"] == 99
    assert counts["basic_lands"] + counts["nonbasic_lands"] == counts["lands"]
    assert sum(counts["mana_value_of_nonland"].values()) == counts["nonland_cards"]
    assert sum(counts["role_groups"].values()) == counts["nonland_cards"]
    assert counts["creatures"] + sum(counts["nonland_types"].values()) == counts["nonland_cards"]
    deck_names = {
        m.group(2) for x in dc.DECK.read_text(encoding="utf-8").splitlines()
        if (m := re.match(r"^(\d+)\s+(.+?)\s*$", x))
    }  # fmt: skip
    assert len(deck_names) > 50
    text = (V4 / "deck_context_v4.md").read_text(encoding="utf-8")
    assert [n for n in deck_names if n != dc.COMMANDER and gd.whole_word_hits(text, [n])] == []


def test_deck_context_refuses_a_card_without_facts() -> None:
    with pytest.raises(ValueError, match="without facts"):
        dc.counts([(1, "A Card That Does Not Exist")], {})


def test_a_land_counts_as_a_fetch_only_when_its_text_says_so() -> None:
    def land(name: str, text: str, produced: str) -> dict:
        return {
            "name": name,
            "is_land_front": True,
            "produced_mana": produced,
            "faces": [{"oracle_text": text}],
        }

    facts = {
        "Fetcher": land(
            "Fetcher", "{T}, Sacrifice: Search your library for a basic land card.", ""
        ),
        "Wastes Like": land("Wastes Like", "{T}: Add {C}.", "C"),
        "Painland": land("Painland", "{T}: Add {G}.", "G"),
    }
    out = dc.counts([(1, "Fetcher"), (1, "Wastes Like"), (1, "Painland")], facts)
    assert out["lands_that_fetch_a_basic"] == 1 and out["nonbasic_lands"] == 3
    assert out["lands_making_colour"]["G"] == 1


# ---------------------------------------------------------------- content list of plan section 4


def test_the_nine_required_contents_are_in_the_guide(guide: str) -> None:
    assert "## The fixed order for every card" in guide  # 1 order before the numbers
    assert guide.index("## The fixed order for every card") < guide.index("## The criteria")
    assert "**N counts costs only.**" in guide and "never adds value" in guide  # 2 N, not D
    assert "N never adds value; it only subtracts" in guide
    for fm in range(1, 11):  # 3 FM1 to FM10, each with a shape
        row = re.search(rf"^\| FM{fm} \|(.+)$", guide, flags=re.MULTILINE)
        assert row is not None, f"FM{fm} missing"
        assert row.group(1).count("|") == 3, f"FM{fm}: needs mode, rule and shape cells"
        shape = row.group(1).split("|")[2]
        assert FM_RANGE.search(shape), f"FM{fm}: the shape cell needs an expected criterion range"
    for rule in (
        "A1",
        "A2",
        "A3",
        "B1",
        "B2",
        "B3",
        "B4",
        "C1",
        "C2",
        "C3",
        "C4",
        "D1",
        "D2",
        "D3",
    ):
        assert f"**{rule}" in guide, rule  # 4 rules v4
    for gone in ("**A4", "**A5"):
        assert gone not in guide, gone  # the H ceilings are gone
    for level in ("**0**", "**25**", "**50**", "**75**", "**100**"):
        assert level in guide  # 5 functional scale
    assert "ANCHORS" not in guide and "{{" not in guide
    assert guide.count("#### Spells") == 1 and guide.count("#### Lands") == 1  # 6 tables
    assert "## The deck around the card (counts only)" in guide  # 7 deck context
    assert "Do not collapse values onto 25, 50 and 75" in guide  # 8 intermediate values
    assert "If you hesitate" in guide and "take the lower one" in guide
    assert "The note comes before the value" in guide  # 9 output format
    assert "one value per line" in guide


def test_the_scale_and_the_rules_use_no_popularity_language(head: str) -> None:
    scale = head.split("## The scale")[1].split("## The criteria")[0].lower()
    assert not any(w in scale for w in BANNED), scale
    rules_v4 = head.split("## Rules v4")[1].split("## Named failure modes")[0].lower()
    assert not any(w in rules_v4 for w in BANNED)
    assert "h 30 to 40" not in rules_v4 and "h 45 to 55" not in rules_v4  # no H bands


def test_failure_mode_caps_match_the_pilot_gate(guide: str) -> None:
    rows = {
        m.group(1): m.group(2)
        for m in re.finditer(r"^\| (FM[123]) \|(.+)$", guide, flags=re.MULTILINE)
    }
    assert sorted(rows) == ["FM1", "FM2", "FM3"]
    for fm, caps in ev.FM_CAPS.items():
        for crit in ("F", "K"):
            found = re.findall(rf"\b{crit} (?:at most|0 to) (\d+)", rows[fm])
            assert found, (fm, crit)
            assert all(int(v) <= caps[crit] for v in found), (fm, crit, found, caps)
            assert max(int(v) for v in found) == caps[crit], (fm, crit, found, caps)


def test_the_guide_forbids_what_the_blindness_check_scans_for(guide: str) -> None:
    low = " ".join(guide.lower().split())
    assert "never refer to an earlier rating" in low
    assert "never use, look up or guess how often a card is played" in low


# ---------------------------------------------------------------- the names in the guide


def test_no_pool_card_name_stands_outside_the_anchor_tables(
    head: str, facts: dict[str, dict]
) -> None:
    assert gd.whole_word_hits(head, sorted(facts)) == []


def test_the_anchor_tables_name_only_anchor_cards(
    guide: str, anchors: dict, facts: dict[str, dict]
) -> None:
    tables = "#### Spells" + guide.split("#### Spells", 1)[1]
    names = {n for n in facts if n not in anchors["rows"]}
    assert len(names) > 800
    stray = gd.whole_word_hits(tables, sorted(names))
    assert stray == [], stray


def test_every_anchor_row_is_in_the_tables_with_its_value_and_no_source_label(
    guide: str, anchors: dict
) -> None:
    tables = "#### Spells" + guide.split("#### Spells", 1)[1]
    n_rows = 0
    for group in ("spell", "land"):
        for rows in anchors[group].values():
            for r in rows:
                n_rows += 1
                assert re.search(rf"(?<![\w']){re.escape(r['card'])}: ", tables), r["card"]
    assert n_rows >= 100
    for label in ("v1 fixed", "v1 mean", "(consensus)", "(proposal)", "v1_", "v2_proposal"):
        assert label not in tables, label
    assert not any(w in tables.lower() for w in BANNED)


def test_the_fixed_anchor_descriptions_agree_with_the_oracle_text(facts: dict[str, dict]) -> None:
    phrase = {
        "Counterspell": "counter target spell",
        "Cultivate": "search your library for up to two basic land cards",
        "Farseek": "plains, island, swamp, or mountain",
        "Sol Ring": "add {c}{c}",
        "Swords to Plowshares": "exile target creature",
        "Llanowar Elves": "add {g}",
        "Selesnya Guildgate": "enters tapped",
        "Evolving Wilds": "sacrifice this land",
        "Simic Growth Chamber": "return a land you control to its owner's hand",
        "Command Tower": "commander's color identity",
    }
    assert sorted(gd.FIXED_WHY) == sorted(phrase)
    for name, why in gd.FIXED_WHY.items():
        row = facts[name]
        text = " ".join(f["oracle_text"] for f in row["faces"]).lower().replace("\n", " ")
        assert phrase[name] in text, name
        mv = re.match(r"(\d) mana ", why)
        if mv:
            assert int(mv.group(1)) == int(row["mana_value"]), name
        kind = "land" if row["is_land_front"] else str(row["type_line"]).split()[0].lower()
        assert kind in why.lower(), (name, kind)


def test_every_anchor_with_a_v1_grade_text_has_a_description(anchors: dict) -> None:
    graded = {
        r["card"]
        for g in ("spell", "land")
        for rows in anchors[g].values()
        for r in rows
        if str(r["why"]).startswith("v1 fixed")
    }
    assert len(graded) == 10
    assert graded == set(gd.FIXED_WHY)


# ---------------------------------------------------------------- leave-one-anchor-out and strikes


def test_an_excluded_anchor_is_gone_from_every_table_and_the_rest_is_untouched(
    guide: str, anchors: dict
) -> None:
    out = gd.render_guide(exclude=["Counterspell", "Command Tower"], struck=())
    assert gd.whole_word_hits(out, ["Counterspell", "Command Tower"]) == []
    assert gd.whole_word_hits(guide, ["Counterspell", "Command Tower"]) == [
        "Command Tower",
        "Counterspell",
    ]
    assert gd.render_guide(exclude=[], struck=()) == guide
    assert out.count("| value |") <= guide.count("| value |")
    assert "Path to Exile" in out and "Sol Ring" in out


def test_leave_out_matches_names_case_insensitively_and_drops_empty_rows(anchors: dict) -> None:
    only = [r["card"] for r in anchors["spell"]["F"] if int(r["value"]) == 0]
    assert len(only) == 1, only  # a level with a single reference card
    out = gd.render_guide(exclude=[only[0].upper()], struck=())
    assert not re.search(
        r"^\| 0 \|", out.split("**F Chulane synergy**")[1].split("**T table")[0], re.M
    )


def test_struck_anchors_leave_the_tables_and_at_most_three_can_be_struck() -> None:
    out = gd.render_guide(struck=["Sol Ring", "Winds of Rath", "Preordain"])
    assert gd.whole_word_hits(out, ["Sol Ring", "Winds of Rath", "Preordain"]) == []
    with pytest.raises(gd.GuideError, match="at most 3"):
        gd.render_guide(struck=["Sol Ring", "Winds of Rath", "Preordain", "Path to Exile"])


def test_a_body_without_its_placeholders_is_refused(tmp_path: Path) -> None:
    bad = tmp_path / "body.md"
    bad.write_text("no placeholders\n", encoding="utf-8")
    with pytest.raises(gd.GuideError, match="placeholder"):
        gd.render_guide(body=bad)
    twice = tmp_path / "twice.md"
    twice.write_text("{{DECK_CONTEXT}} {{DECK_CONTEXT}} {{ANCHORS}}\n", encoding="utf-8")
    with pytest.raises(gd.GuideError, match="exactly once"):
        gd.render_guide(body=twice)


def test_strike_file_is_read_and_capped(tmp_path: Path) -> None:
    f = tmp_path / "strikes.json"
    assert gd.load_strikes(tmp_path / "none.json") == []
    f.write_text(json.dumps({"struck": ["A", "B"]}), encoding="utf-8")
    assert gd.load_strikes(f) == ["A", "B"]
    f.write_text(json.dumps({"struck": ["A", "B", "C", "D"]}), encoding="utf-8")
    with pytest.raises(gd.GuideError, match="at most 3"):
        gd.load_strikes(f)


# ---------------------------------------------------------------- schema and instructions


def test_the_schema_names_the_fields_and_lines_the_evaluator_parses() -> None:
    schema = json.loads((V4 / "output_schema_v4.json").read_text(encoding="utf-8"))
    card = schema["$defs"]["card_line"]
    crit = schema["$defs"]["criterion_line"]
    assert tuple(card["required"]) == tuple(ev.v3.CARD_KEYS)
    assert tuple(crit["properties"]["criterion"]["enum"]) == tuple(ev.v3.LINE_ORDER)
    assert crit["properties"]["value"]["multipleOf"] == 5
    assert crit["required"][:2] == ["criterion", "note"]  # the note before the value


def test_the_example_in_the_instructions_is_a_valid_card_for_the_evaluator() -> None:
    text = (V4 / "v4_rater_instructions.md").read_text(encoding="utf-8")
    block = re.search(r"```\n(.+?)\n```", text, flags=re.DOTALL)
    assert block is not None
    lines = block.group(1).splitlines()
    assert len(lines) == 8
    parsed = ev.v3.parse_output(lines, ["00000000-0000-0000-0000-000000000000"])
    card = parsed["cards"][0]
    assert card["valid"] is True and card["problems"] == [] and card["schema_maengel"] == []
    assert sorted(card["werte"]) == sorted(ev.v3.LINE_ORDER)
    assert parsed["orphans"] == [] and parsed["extra_cards"] == 0


def test_the_instructions_carry_the_placeholders_and_the_tool_limit() -> None:
    text = (V4 / "v4_rater_instructions.md").read_text(encoding="utf-8")
    for token in ("<RATER_DIR>", "<C>"):
        assert token in text, token
    assert f"at most {ev.TOOL_CALLS_MAX} tool calls" in text
    for forbidden in ("shell", "web fetch", "web search", "Glob", "Grep", "another agent"):
        assert forbidden in text, forbidden
    assert "Use only the Read and Write tools" in text
    assert sorted(set(re.findall(r"<[A-Z_]+>", text))) == ["<C>", "<RATER_DIR>"]
    assert (
        "v4_output.jsonl" in text and "v4_output_" not in text
    )  # a neutral name, no letter, no chunk
    assert "never `50.0`" in text  # the parser takes integers only


def test_rater_facing_texts_give_no_hint_at_the_study_design(guide: str) -> None:
    text = (V4 / "v4_rater_instructions.md").read_text(encoding="utf-8")
    hints = re.compile(
        r"other raters?|another rater|raters have|you are rater|checked later|checked against|"
        r"\bpilots?\b|\bpanel\b|\bretest\b|\bchunks?\b|left out of your tables|"
        r"hidden anchor|\bstudy\b|\bthresholds?\b",
        re.IGNORECASE,
    )
    assert hints.findall(guide) == []
    assert hints.findall(text) == []
    assert "Ratings go wrong in these ten ways" in guide
