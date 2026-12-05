"""Tests of the rating v4 anchor set builder (Refs #2108).

The builder reads only committed v2 data (anchors, F1 ratings, pooled second run, G1 audit sample,
facts) and applies the pre-registered selection procedure of the v3 plan (I2) with seed 20261128.
Every test either re-derives a number from the committed inputs or mutates a copy of the anchor
set and expects the check function to raise.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "data/research/chulane_rubric_v2_20261118"
V3 = ROOT / "data/research/chulane_rubric_v3_20261123"
V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
SCRIPT = V4 / "scripts/build_anchors_v4.py"
CRITERIA = ("E", "F", "T", "R", "K", "N")
BANNED_WORDS = ("staple", "popular", "played in", "best-in", "most decks")
ONLY_H_CARDS = {
    "Avacyn's Pilgrim",
    "Cryptic Caves",
    "Negate",
    "Reality Shift",
    "Tatyova, Benthic Druid",
    "Temple of Plenty",
}


def _load_builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_anchors_v4", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load the anchor builder")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b4 = _load_builder()


@pytest.fixture(scope="module")
def inputs():
    return b4.load_inputs()


@pytest.fixture(scope="module")
def baselines_available():
    # The candidate functions of the plan are the v3 baseline script, which needs numpy; the
    # CI test environment has none. Without it the tests that compute the candidate lists are
    # NOT RUN (never a pass); everything else runs everywhere.
    pytest.importorskip("numpy", reason="NOT RUN (not a pass): numpy is not installed")


@pytest.fixture(scope="module")
def built(inputs, baselines_available):
    return b4.build(inputs)


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads((V4 / "anchors_v4.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def v2_anchors() -> dict:
    return json.loads((V2 / "anchors.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pool_names(inputs) -> set[str]:
    return {p["card"] for p in inputs.pairs}


def test_rebuild_is_byte_identical_to_committed_files(built) -> None:
    assert b4.render_json(built).encode("utf-8") == (V4 / "anchors_v4.json").read_bytes()
    assert b4.render_md(built).encode("utf-8") == (V4 / "anchors_v4.md").read_bytes()


def test_candidate_lists_equal_the_v3_baselines(inputs, baselines_available) -> None:
    expected = json.loads((V3 / "v3_baselines.json").read_text(encoding="utf-8"))[
        "anker_kandidaten"
    ]
    assert b4.candidate_report(inputs) == expected  # stage 1 lists exactly, stage 2 counts exactly


def test_pool_has_922_cards_and_old_anchor_names_are_all_in_it(inputs, v2_anchors) -> None:
    assert len(inputs.pairs) == 922
    names = {p["card"] for p in inputs.pairs}
    old = {r["card"] for t in ("spell", "land") for rows in v2_anchors[t].values() for r in rows}
    assert old <= names


def test_committed_schema_and_no_h_table(committed) -> None:
    assert committed["schema"] == "rating-v4-anchors-1"
    assert committed["seed"] == 20261128
    assert committed["criteria"] == list(CRITERIA)
    assert set(committed["spell"]) == set(CRITERIA)
    assert set(committed["land"]) == {"E", "F", "R", "N"}
    for group in ("spell", "land"):
        assert "H" not in committed[group]
        assert "D" not in committed[group]


def test_e_f_t_r_k_rows_of_old_anchors_are_unchanged(committed, v2_anchors) -> None:
    compared = 0
    for group in ("spell", "land"):
        for crit in "EFTRK":
            old = v2_anchors[group].get(crit)
            if old is None:
                continue
            compared += 1
            kept = [r for r in committed[group][crit] if r["kind"] != "v4_consensus"]
            assert sorted(kept, key=lambda r: (r["value"], r["card"])) == sorted(
                old, key=lambda r: (r["value"], r["card"])
            )
    assert compared >= 5, "the old criterion tables were found"


def test_old_n_rows_are_100_minus_d(committed, v2_anchors) -> None:
    for group in ("spell", "land"):
        old_d = {r["card"]: r for r in v2_anchors[group]["D"]}
        n_old = {r["card"]: r for r in committed[group]["N"] if r["kind"] != "v4_consensus"}
        assert set(n_old) == set(old_d)
        for card, row in n_old.items():
            assert row["value"] == 100 - old_d[card]["value"]
            assert row["kind"] == old_d[card]["kind"]
    spell_n = {
        r["card"]: r["value"] for r in committed["spell"]["N"] if r["kind"] != "v4_consensus"
    }
    assert spell_n == {
        "Winds of Rath": 100,
        "Rites of Flourishing": 75,
        "Rampaging Baloths": 50,
        "Elvish Mystic": 25,
        "Arcane Signet": 0,
    }


def test_values_are_multiples_of_five_and_in_range(committed) -> None:
    n_rows = 0
    for group in ("spell", "land"):
        for rows in committed[group].values():
            for r in rows:
                n_rows += 1
                assert r["value"] % 5 == 0
                assert 0 <= r["value"] <= 100
    assert n_rows >= 30, "the anchor tables were found"


def test_every_anchor_card_is_in_the_pool(committed, pool_names) -> None:
    assert set(committed["rows"]) <= pool_names
    for group in ("spell", "land"):
        for rows in committed[group].values():
            assert {r["card"] for r in rows} <= pool_names


def test_rows_are_consistent_with_the_tables(committed) -> None:
    from_tables: dict[str, dict[str, int]] = {}
    kinds: dict[str, set[str]] = {}
    for group in ("spell", "land"):
        for crit, rows in committed[group].items():
            for r in rows:
                from_tables.setdefault(r["card"], {})[crit] = r["value"]
                kinds.setdefault(r["card"], set()).add(group)
    assert set(from_tables) == set(committed["rows"])
    for card, entry in committed["rows"].items():
        assert entry["rows"] == from_tables[card]
        assert kinds[card] == {entry["kind"]}
        assert re.fullmatch(r"[0-9a-f-]{36}", entry["oracle_id"])


def test_no_card_twice_in_one_criterion_table(committed) -> None:
    n_tables = 0
    for group in ("spell", "land"):
        for crit, rows in committed[group].items():
            n_tables += 1
            names = [r["card"] for r in rows]
            assert names, (group, crit)
            assert len(names) == len(set(names)), (group, crit)
    assert n_tables >= 6, "the criterion tables were found"


def test_counts_match_the_plan(committed, v2_anchors) -> None:
    counts = committed["counts"]
    old_cards = {
        r["card"]
        for t in ("spell", "land")
        for crit, rows in v2_anchors[t].items()
        if crit != "H"
        for r in rows
    }
    assert len(old_cards) == 40
    assert counts["old_cards"] == 40
    assert counts["retired_only_h_cards"] == sorted(ONLY_H_CARDS)
    assert not ONLY_H_CARDS & set(committed["rows"])
    assert counts["anchor_cards"] == len(committed["rows"]) <= 61
    assert counts["spell_cards"] + counts["land_cards"] == counts["anchor_cards"]
    assert counts["new_criterion"] <= 18
    assert counts["new_n"] <= 3
    assert counts["new_criterion"] == sum(
        1 for c in committed["cells"] if c["criterion"] in "EFTRK" and c["card"]
    )
    assert counts["new_n"] == sum(
        1 for c in committed["cells"] if c["criterion"] == "N" and c["card"]
    )
    new_kind = [
        r for rows in committed["spell"].values() for r in rows if r["kind"] == "v4_consensus"
    ]
    assert len(new_kind) == counts["new_criterion"] + counts["new_n"]
    assert not any(r["kind"] == "v4_consensus" for rows in committed["land"].values() for r in rows)


def test_empty_cells_are_listed_and_match_the_plan(committed) -> None:
    empty = [f"{c['criterion']}{c['level']}" for c in committed["cells"] if c["card"] is None]
    assert committed["counts"]["empty_cells"] == empty
    assert {"T70", "K70", "N70"} <= set(empty)
    for cell in committed["cells"]:
        if cell["card"] is None:
            assert cell["stage"] is None
            assert cell["candidates"] == 0


def test_cells_follow_the_two_stage_procedure(committed, inputs, baselines_available) -> None:
    report = b4.candidate_report(inputs)
    s1 = report["stufe1_F1_R2_G1_hoechstens_5_auseinander"]
    s2 = report["stufe2_F1_gleich_R2_gleich_Stufe_anzahl"]
    n1, n2 = report["N_mittelstufen"]["stufe1"], report["N_mittelstufen"]["stufe2_anzahl"]
    order = [(c, lv) for c in "EFTRKN" for lv in (30, 40, 60, 70)]
    assert [(c["criterion"], c["level"]) for c in committed["cells"]] == order
    for cell in committed["cells"]:
        crit, lv = cell["criterion"], str(cell["level"])
        l1 = n1[lv] if crit == "N" else s1[crit][lv]
        c2 = n2[lv] if crit == "N" else s2[crit][lv]
        if l1:
            assert cell["stage"] == 1 and cell["candidates"] == len(l1)
            assert cell["card"] in l1
        elif c2:
            assert cell["stage"] == 2 and cell["candidates"] == c2
            assert cell["card"] is not None
        else:
            assert cell["card"] is None and cell["stage"] is None
    for cell in committed["cells"]:
        if cell["card"]:
            row = [r for r in committed["spell"][cell["criterion"]] if r["card"] == cell["card"]]
            assert len(row) == 1
            assert row[0]["value"] == cell["level"] and row[0]["kind"] == "v4_consensus"


def test_selection_is_deterministic_and_seeded(inputs, built) -> None:
    again = b4.build(inputs)
    assert b4.render_json(again) == b4.render_json(built)
    assert built["seed"] == 20261128


def test_new_why_texts_are_short_and_neutral(committed) -> None:
    n_consensus = 0
    for group in ("spell", "land"):
        for rows in committed[group].values():
            for r in rows:
                low = r["why"].lower()
                assert not any(w in low for w in BANNED_WORDS), r
                if r["kind"] == "v4_consensus":
                    n_consensus += 1
                    assert 1 <= len(r["why"].split()) <= 20, r
                    assert re.search(r"\d+%|\$|€|price", low) is None, r
    assert n_consensus >= 1, "the new consensus rows were found"


def test_md_has_the_guide_layout(committed) -> None:
    md = (V4 / "anchors_v4.md").read_text(encoding="utf-8")
    assert md.startswith("#### Spells\n")
    assert "#### Lands (judge a land as a land)" in md
    for name, n in (
        ("**E efficiency**", 2),
        ("**F Chulane synergy**", 2),
        ("**T table impact**", 1),
        ("**R reliability**", 2),
        ("**K engine and combo potential**", 1),
    ):
        assert md.count(name) == n, name
    assert "**H holistic**" not in md
    assert "**D low deck cost" not in md
    assert md.count("**N cost and risk") == 2
    assert "| value | anchor cards (source) |" in md
    for rows in committed["spell"].values():
        for r in rows:
            assert r["card"] in md


def test_check_accepts_the_committed_set(committed, pool_names) -> None:
    b4.check_anchor_set(committed, pool_names)


def test_check_rejects_a_value_that_is_not_a_multiple_of_five(committed, pool_names) -> None:
    bad = copy.deepcopy(committed)
    bad["spell"]["E"][0]["value"] = 33
    with pytest.raises(ValueError, match="multiple of 5"):
        b4.check_anchor_set(bad, pool_names)


def test_check_rejects_an_h_table(committed, pool_names) -> None:
    bad = copy.deepcopy(committed)
    bad["spell"]["H"] = [{"card": "Storm Crow", "value": 0, "kind": "v1_consensus", "why": "x"}]
    with pytest.raises(ValueError, match="H"):
        b4.check_anchor_set(bad, pool_names)
    bad2 = copy.deepcopy(committed)
    bad2["land"]["H"] = []
    with pytest.raises(ValueError, match="H"):
        b4.check_anchor_set(bad2, pool_names)


def test_check_rejects_a_card_outside_the_pool(committed, pool_names) -> None:
    bad = copy.deepcopy(committed)
    bad["spell"]["E"][0]["card"] = "Not A Pool Card"
    with pytest.raises(ValueError, match="pool"):
        b4.check_anchor_set(bad, pool_names)


def test_check_rejects_a_card_twice_in_one_criterion(committed, pool_names) -> None:
    bad = copy.deepcopy(committed)
    bad["spell"]["E"].append(copy.deepcopy(bad["spell"]["E"][0]))
    with pytest.raises(ValueError, match="twice"):
        b4.check_anchor_set(bad, pool_names)


def test_check_rejects_rows_that_disagree_with_the_tables(committed, pool_names) -> None:
    bad = copy.deepcopy(committed)
    card = next(iter(bad["rows"]))
    crit = next(iter(bad["rows"][card]["rows"]))
    bad["rows"][card]["rows"][crit] = (bad["rows"][card]["rows"][crit] + 5) % 105
    with pytest.raises(ValueError, match="rows"):
        b4.check_anchor_set(bad, pool_names)


def test_check_rejects_a_popularity_word_in_a_why_text(committed, pool_names) -> None:
    bad = copy.deepcopy(committed)
    bad["spell"]["E"][0]["why"] = "a staple in most decks"
    with pytest.raises(ValueError, match="why"):
        b4.check_anchor_set(bad, pool_names)


def test_check_rejects_too_many_anchor_cards(committed, pool_names) -> None:
    bad = copy.deepcopy(committed)
    extra = sorted(pool_names - set(bad["rows"]))[:25]
    for name in extra:
        bad["spell"]["E"].append({"card": name, "value": 50, "kind": "v4_consensus", "why": "x"})
        bad["rows"][name] = {"oracle_id": "0" * 36, "kind": "spell", "rows": {"E": 50}}
    with pytest.raises(ValueError):
        b4.check_anchor_set(bad, pool_names)
