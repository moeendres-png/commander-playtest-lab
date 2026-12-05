"""Rating v4 pilot class lists and seeded draw (Refs #2108, plan section 5)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "data/research/chulane_rubric_v4_20261204"
SCRIPT = DIR / "scripts/select_pilot_v4.py"
CLASSES = DIR / "pilot_classes_v4.json"

_spec = importlib.util.spec_from_file_location("select_pilot_v4", SCRIPT)
assert _spec is not None and _spec.loader is not None
sp = importlib.util.module_from_spec(_spec)
sys.modules["select_pilot_v4"] = sp
_spec.loader.exec_module(sp)


def card(
    name: str,
    text: str,
    *,
    type_line: str = "Creature — Bird",
    keywords: list[str] | None = None,
    mana_cost: str = "{1}{U}",
    layout: str = "normal",
    oid: str | None = None,
) -> dict[str, Any]:
    is_land = "Land" in type_line
    return {
        "name": name,
        "oracle_id": oid or f"oid-{name}",
        "type_line": type_line,
        "type_group": type_line.split(" —")[0].split(" ")[-1] if " — " in type_line else type_line,
        "layout": layout,
        "mana_cost": mana_cost,
        "keywords": keywords or [],
        "has_oracle_text": bool(text),
        "is_creature_front": type_line.startswith("Creature")
        or "Creature" in type_line.split(" // ")[0],
        "is_land_front": is_land,
        "faces": [
            {"name": name, "oracle_text": text, "mana_cost": mana_cost, "type_line": type_line}
        ],
    }


# ---------------------------------------------------------------- rule controls


def test_fm1_positive_and_negative_controls() -> None:
    assert sp.is_fm1(card("Vanilla", ""))
    assert sp.is_fm1(card("Wind Drake", "Flying", keywords=["Flying"]))
    assert sp.is_fm1(
        card(
            "Reminder",
            "Flying (This creature can't be blocked except by creatures with flying.)",
            keywords=["Flying"],
        )
    )
    assert sp.is_fm1(
        card(
            "Two",
            "Flying, first strike\nVigilance",
            keywords=["Flying", "First strike", "Vigilance"],
        )
    )
    assert sp.is_fm1(
        card("Prot", "Protection from red", keywords=["Protection"]),
    )
    # an enters trigger, an activated ability, a static line: not a body without function
    assert not sp.is_fm1(
        card("Etb", "Flying\nWhen this creature enters, you gain 2 life.", keywords=["Flying"])
    )
    assert not sp.is_fm1(card("Tap", "{T}: Add {G}."))
    assert not sp.is_fm1(
        card("Lord", "Flying\nOther Birds you control get +1/+1.", keywords=["Flying"])
    )
    assert not sp.is_fm1(card("Cyc", "Cycling {2}", keywords=["Cycling"]))
    # not a creature, or not a single normal face
    assert not sp.is_fm1(card("Relic", "", type_line="Artifact"))
    assert not sp.is_fm1(card("Dfc", "Flying", keywords=["Flying"], layout="transform"))
    multi = card("Two Face", "Flying", keywords=["Flying"])
    multi["faces"].append(dict(multi["faces"][0]))
    assert not sp.is_fm1(multi)


BOUNCE = "Return target creature you control to its owner's hand."


def test_fm2_positive_and_negative_controls() -> None:
    assert sp.is_fm2(card("Save", BOUNCE, type_line="Instant", mana_cost="{U}"))
    assert sp.is_fm2(
        card(
            "Blink",
            "Exile target creature you control, then return it to the battlefield under your control.",
            type_line="Instant",
        )
    )
    assert sp.is_fm2(
        card(
            "Blink2",
            "Exile target creature you control. Return it to the battlefield under your control.",
            type_line="Sorcery",
        )
    )
    assert sp.is_fm2(
        card("Enter", "When this enchantment enters, " + BOUNCE.lower(), type_line="Enchantment")
    )
    # repeat mechanisms
    assert not sp.is_fm2(card("Act", "{1}{U}: " + BOUNCE, type_line="Artifact"))
    assert not sp.is_fm2(
        card("Wh", "Whenever you cast a spell, " + BOUNCE.lower(), type_line="Enchantment")
    )
    assert not sp.is_fm2(
        card(
            "Upkeep", "At the beginning of your upkeep, " + BOUNCE.lower(), type_line="Enchantment"
        )
    )
    # creatures, lands and other cards' creatures
    assert not sp.is_fm2(card("Body", BOUNCE, type_line="Creature — Wizard"))
    assert not sp.is_fm2(card("Land", BOUNCE, type_line="Land"))
    assert not sp.is_fm2(
        card("Opp", "Return target creature to its owner's hand.", type_line="Instant")
    )
    assert not sp.is_fm2(
        card(
            "Opp2",
            "Return target creature an opponent controls to its owner's hand.",
            type_line="Instant",
        )
    )
    assert not sp.is_fm2(card("Draw", "Draw a card.", type_line="Instant"))


def test_fm3_positive_and_negative_controls() -> None:
    assert sp.is_fm3(
        card(
            "Second",
            "Whenever you draw your second card each turn, create a Treasure.",
            type_line="Enchantment",
        )
    )
    assert sp.is_fm3(card("Any", "Whenever you draw a card, scry 1.", type_line="Enchantment"))
    assert sp.is_fm3(
        card(
            "Except",
            "Each card you draw except the first each turn costs {1} less.",
            type_line="Enchantment",
        )
    )
    both = card("Dfc", "Flying", keywords=["Flying"], layout="transform")
    both["faces"].append(
        {"name": "B", "oracle_text": "Whenever you draw your third card each turn, draw."}
    )
    assert sp.is_fm3(both)
    assert not sp.is_fm3(card("Plain", "Draw a card.", type_line="Instant"))
    assert not sp.is_fm3(
        card("Opp", "Whenever an opponent draws a card, you gain 1 life.", type_line="Enchantment")
    )


def test_twin_pairing_greedy_and_conditions() -> None:
    a = card("A", "Flying, then {T}: Add {G}", type_line="Artifact", oid="01")
    b = card("B", "Flying,   THEN {t}: add {g}", type_line="Artifact", oid="02")
    c = card("C", "Flying, then {T}: Add {G}", type_line="Artifact", oid="03")
    d = card("D", "Flying, then {T}: Add {G}", type_line="Artifact", mana_cost="{2}", oid="04")
    e = card("E", "Flying, then {T}: Add {G}", type_line="Enchantment", oid="05")
    f = card("F", "Other text", type_line="Artifact", oid="06")
    pairs = sp.twin_pairs([c, f, e, d, b, a])
    assert pairs == [["01", "02"]]  # greedy: 03 matches too but 01 and 02 are used; 04, 05 differ
    # the same card twice is not a pair
    assert sp.twin_pairs([a, dict(a)]) == []


def test_stratify_priority_and_disjointness_on_synthetic_pool() -> None:
    pool = [
        card("Unfair", "", oid="u1"),
        card("Vanilla", "", oid="v1"),
        card("Anchor", "", oid="an"),
    ]
    pooled = {
        "u1": {"H_pooled": 70.0, "H_F1": 0.0, "H_R2": 0.0},
        "v1": {"H_pooled": 70.0, "H_F1": 0.0, "H_R2": 0.0},
        "an": {"H_pooled": 70.0, "H_F1": 0.0, "H_R2": 0.0},
    }
    cls = sp.stratify(pool, pooled, unfair_ids={"u1"}, anchor_ids={"an"})
    assert [c["oracle_id"] for c in cls["kaum_fair"]] == ["u1"]
    assert [c["oracle_id"] for c in cls["FM1"]] == ["v1"]  # first matching stratum, not spitze
    assert cls["spitze"] == []
    assert [c["oracle_id"] for c in cls["anchor"]] == ["an"]


def test_stratify_score_strata_boundaries() -> None:
    def mk(
        i: int, h: float, d: float, creature: bool = True
    ) -> tuple[dict[str, Any], dict[str, float]]:
        c = card(
            f"c{i}",
            f"Whenever this attacks, scry {i}.",
            type_line="Creature — Elf" if creature else "Enchantment",
            oid=f"{i:03d}",
        )
        return c, {"H_pooled": h, "H_F1": 50.0, "H_R2": 50.0 + d}

    rows = [
        mk(1, 65.0, 7),  # spitze
        mk(2, 64.9, 7),  # rest
        mk(3, 55.0, 7),  # grenz
        mk(4, 40.0, 7),  # grenz
        mk(5, 39.9, 3),  # kontrolle (creature)
        mk(6, 20.0, -4.9, creature=False),  # kontrolle other
        mk(7, 20.0, 5.0),  # rest (|d| = 5 is not < 5)
        mk(8, 20.0, -15.0),  # schwer
        mk(9, 20.0, 14.9),  # rest
    ]
    pool = [c for c, _ in rows]
    pooled = {c["oracle_id"]: p for c, p in rows}
    cls = sp.stratify(pool, pooled, unfair_ids=set(), anchor_ids=set())
    ids = {
        k: [c["oracle_id"] for c in v]
        for k, v in cls.items()
        if k not in ("zwillinge", "kontrolle")
    }
    assert ids["spitze"] == ["001"]
    assert ids["grenz"] == ["003", "004"]
    assert ids["schwer"] == ["008"]
    assert [c["oracle_id"] for c in cls["kontrolle"]["creature"]] == ["005"]
    assert [c["oracle_id"] for c in cls["kontrolle"]["other"]] == ["006"]
    assert ids["rest"] == ["002", "007", "009"]


# ---------------------------------------------------------------- the committed file


def _classes() -> dict[str, Any]:
    return json.loads(CLASSES.read_text(encoding="utf-8"))


def test_classes_file_rebuilds_byte_identically() -> None:
    assert sp.build_bytes(ROOT) == CLASSES.read_bytes()


def test_classes_file_schema_and_sizes() -> None:
    data = _classes()
    assert data["schema"] == "rating-v4-pilot-classes-1"
    assert data["order"] == list(sp.ORDER)
    assert data["quotas"] == dict(sp.QUOTAS)
    assert sum(sp.QUOTAS.values()) == 90
    for name in sp.ORDER:
        assert name in data["classes"]
        assert name in data["sizes"]
    assert set(data["source_sha256"]) >= {
        "data/research/chulane_rubric_v3_20261123/facts_v2.jsonl",
        "data/research/chulane_rubric_v3_20261123/phaseA_unfair_cards.json",
        "data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl",
    }
    for name in ("FM1", "FM2", "FM3"):
        assert "regex" in data["rules"][name] or "text" in data["rules"][name]
        assert data["rules"][name]["text"]
    assert data["anchors_excluded"] == len(data["anchor_cards"]) > 0
    assert json.dumps(data, sort_keys=True, indent=1) + "\n" == CLASSES.read_text(encoding="utf-8")


def test_classes_disjoint_cover_pool_and_exclude_anchors() -> None:
    data = _classes()
    members = sp.class_members(data)
    assert len(members) == 922
    anchors = {c["oracle_id"] for c in data["anchor_cards"]}
    assert {oid for oid, cl in members.items() if cl == "anchor"} == anchors
    seen: list[str] = []
    for name in sp.ORDER:
        seen.extend(sp.flat_ids(data["classes"][name]))
    seen.extend(c["oracle_id"] for c in data["classes"]["rest"])
    assert len(seen) == len(set(seen))
    assert not set(seen) & anchors
    assert set(seen) | anchors == set(members)
    for name in sp.ORDER:
        lst = data["classes"][name]
        if name == "zwillinge":
            keys = [[m["oracle_id"] for m in pair] for pair in lst]
            assert keys == sorted(keys)
        elif name == "kontrolle":
            for part in lst.values():
                assert [c["oracle_id"] for c in part] == sorted(c["oracle_id"] for c in part)
        else:
            assert [c["oracle_id"] for c in lst] == sorted(c["oracle_id"] for c in lst)


def test_committed_classes_are_large_enough_or_fill_from_schwer() -> None:
    data = _classes()
    short = sp.shortfalls(data)
    total_short = sum(v for k, v in short.items() if k != "schwer")
    assert short["schwer"] == max(0, sp.QUOTAS["schwer"] - len(data["classes"]["schwer"]))
    assert len(data["classes"]["schwer"]) >= sp.QUOTAS["schwer"] + total_short


def test_fm_units_in_committed_file() -> None:
    units = sp.fm_units(_classes())
    assert set(units) == {"FM1", "FM2", "FM3", "zwillinge"}
    for oid_list in units["zwillinge"]:
        assert len(oid_list) == 2
    assert dict(sp.FM_UNIT_COUNTS) == {"FM1": 8, "FM2": 6, "FM3": 4, "zwillinge": 3}
    drawn = sp.draw(_classes(), 5)
    sub = sp.fm_units(_classes(), drawn)
    short = sp.shortfalls(_classes())
    expected = {
        "FM1": sp.FM_UNIT_COUNTS["FM1"] - short["FM1"],
        "FM2": sp.FM_UNIT_COUNTS["FM2"] - short["FM2"],
        "FM3": sp.FM_UNIT_COUNTS["FM3"] - short["FM3"],
        "zwillinge": sp.FM_UNIT_COUNTS["zwillinge"] - short["zwillinge"] // 2,
    }
    assert {k: len(v) for k, v in sub.items()} == expected


def test_committed_twins_have_identical_text_cost_and_type_group() -> None:
    facts = {
        c["oracle_id"]: c
        for c in sp.read_jsonl(ROOT / "data/research/chulane_rubric_v3_20261123/facts_v2.jsonl")
    }
    pairs = _classes()["classes"]["zwillinge"]
    assert len(pairs) >= 3, "the twin pairs were found"
    for a, b in pairs:
        assert a["oracle_id"] != b["oracle_id"]
        assert sp.twin_key(facts[a["oracle_id"]]) == sp.twin_key(facts[b["oracle_id"]])
        assert a["card"] == facts[a["oracle_id"]]["name"]


# ---------------------------------------------------------------- the draw


def test_draw_quotas_disjoint_deterministic() -> None:
    data = _classes()
    one = sp.draw(data, 12345)
    two = sp.draw(data, 12345)
    assert one == two
    flat = one["cards"]
    assert len(flat) == 90
    ids = [c["oracle_id"] for c in flat]
    assert len(set(ids)) == 90
    anchors = {c["oracle_id"] for c in data["anchor_cards"]}
    assert not set(ids) & anchors
    by_stratum = {s: [c for c in flat if c["stratum"] == s] for s in sp.ORDER}
    short = sp.shortfalls(data)
    for s, q in sp.QUOTAS.items():
        expected = q - short[s] if s != "schwer" else q + sum(short.values())
        assert len(by_stratum[s]) == expected
    members = sp.class_members(data)
    kontrolle = [c["oracle_id"] for c in by_stratum["kontrolle"]]
    creatures = {c["oracle_id"] for c in data["classes"]["kontrolle"]["creature"]}
    assert sum(1 for i in kontrolle if i in creatures) == 10
    pairs = {tuple(m["oracle_id"] for m in p) for p in data["classes"]["zwillinge"]}
    chosen = [c["oracle_id"] for c in by_stratum["zwillinge"]]
    assert len(chosen) == 6
    drawn_pairs = {tuple(chosen[i : i + 2]) for i in range(0, 6, 2)}
    assert drawn_pairs <= pairs
    for c in flat:
        assert members[c["oracle_id"]] == c["stratum"]


def test_draw_differs_between_seeds() -> None:
    data = _classes()
    assert sp.draw(data, 1) != sp.draw(data, 2)


def test_draw_does_not_use_pooled_values() -> None:
    data = _classes()
    text = json.dumps({"classes": data["classes"], "anchor_cards": data["anchor_cards"]})
    assert "H_pooled" not in text and "H_F1" not in text and "H_R2" not in text
    assert "pooled" not in sp.draw.__code__.co_varnames
    out = sp.draw(data, 7)
    assert set(out) == {"schema", "seed", "strata", "cards"}
    assert out["schema"] == "rating-v4-pilot-draw-1"
    assert set(out["cards"][0]) == {"oracle_id", "card", "stratum"}


def test_draw_fills_up_from_schwer_and_raises_when_exhausted() -> None:
    def mem(prefix: str, n: int) -> list[dict[str, str]]:
        return [{"oracle_id": f"{prefix}{i:03d}", "card": f"{prefix}{i}"} for i in range(n)]

    def pair(i: int) -> list[dict[str, str]]:
        return [
            {"oracle_id": f"e{i:03d}", "card": f"e{i}"},
            {"oracle_id": f"e{i + 1:03d}", "card": f"e{i + 1}"},
        ]

    classes: dict[str, Any] = {
        "kaum_fair": mem("a", 3),  # quota 6: short by 3
        "FM1": mem("b", 8),
        "FM2": mem("c", 6),
        "FM3": mem("d", 4),
        "zwillinge": [pair(0), pair(2), pair(4)],
        "laender": mem("f", 10),
        "spitze": mem("g", 8),
        "grenz": mem("h", 14),
        "kontrolle": {"creature": mem("i", 10), "other": mem("j", 10)},
        "schwer": mem("k", 20),
    }
    out = sp.draw({"classes": classes, "quotas": dict(sp.QUOTAS), "order": list(sp.ORDER)}, 99)
    assert len(out["cards"]) == 90
    assert len({c["oracle_id"] for c in out["cards"]}) == 90
    assert sum(1 for c in out["cards"] if c["stratum"] == "kaum_fair") == 3
    assert sum(1 for c in out["cards"] if c["stratum"] == "schwer") == 8 + 3
    assert sp.shortfalls({"classes": classes, "quotas": dict(sp.QUOTAS)})["kaum_fair"] == 3

    classes["schwer"] = mem("k", 10)  # 8 + 3 needed
    with pytest.raises(ValueError, match="schwer"):
        sp.draw({"classes": classes, "quotas": dict(sp.QUOTAS), "order": list(sp.ORDER)}, 99)


def test_cli_draw_writes_json_and_seed_helper(tmp_path: Path) -> None:
    out = tmp_path / "draw.json"
    proc = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "draw", "--seed", "42", "--out", str(out)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["seed"] == 42
    assert written == json.loads(json.dumps(sp.draw(_classes(), 42)))
    assert sp.seed_from_sha("deadbeef0123") == int("deadbeef", 16)


def test_anchor_source_fallback_and_loud_failure(tmp_path: Path) -> None:
    v2 = tmp_path / "data/research/chulane_rubric_v2_20261118"
    v2.mkdir(parents=True)
    (v2 / "anchors.json").write_text(
        json.dumps({"spell": {"E": [{"card": "Alpha"}]}, "land": {"E": [{"card": "Beta"}]}})
    )
    assert sp.anchor_names(tmp_path) == (
        {"Alpha", "Beta"},
        "data/research/chulane_rubric_v2_20261118/anchors.json",
    )
    v4 = tmp_path / "data/research/chulane_rubric_v4_20261204"
    v4.mkdir(parents=True)
    (v4 / "anchors_v4.json").write_text(json.dumps({"rows": {"Gamma": {}, "Delta": {}}}))
    assert sp.anchor_names(tmp_path) == (
        {"Gamma", "Delta"},
        "data/research/chulane_rubric_v4_20261204/anchors_v4.json",
    )
    (v4 / "anchors_v4.json").unlink()
    (v2 / "anchors.json").unlink()
    with pytest.raises(FileNotFoundError):
        sp.anchor_names(tmp_path)


def test_anchor_keys_must_resolve_to_pool_cards() -> None:
    pool = [card("Alpha", "x", oid="o1"), card("Beta", "y", oid="o2")]
    assert sp.resolve_anchors({"Alpha", "o2"}, pool) == {"o1", "o2"}
    with pytest.raises(ValueError, match="Missing"):
        sp.resolve_anchors({"Alpha", "Missing"}, pool)
