"""Tests of the v4 pilot input builder (Refs #2108) with synthetic data only.

The synthetic pool has the real shape: a draw of 90 non-anchor cards in the plan's strata, an anchor
file in the real layout (old and new anchors, spells and lands), facts, card blocks, and a stand-in
guide renderer that prints every anchor name it was NOT asked to drop. The builder's output is
checked against the loaders of ``rating_v4_eval.py`` (manifest and stage) with the pin patched in.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "analysis"


def _load(name: str) -> ModuleType:
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ev = _load("rating_v4_eval")
bi = _load("rating_v4_inputs")

QUOTAS = {
    "kaum_fair": 6, "FM1": 8, "FM2": 6, "FM3": 4, "zwillinge": 6,
    "laender": 10, "spitze": 8, "grenz": 14, "kontrolle": 20, "schwer": 8,
}  # fmt: skip
SEED = 987654321
COMMANDER = "Chulane, Teller of Tales"
FIXED_TEXT = f"Fixed guide text. Commander: {COMMANDER}.\n"


def _hex(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pad(n: int) -> str:
    return f"{n:04d}"


class World:
    """One synthetic pool: draw, anchors, facts, blocks, renderer, template, schema."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.facts: dict[str, dict[str, Any]] = {}
        self.blocks: dict[str, str] = {}
        strata: dict[str, list[str]] = {}
        cards: list[dict[str, str]] = []
        n = 0
        for name, quota in QUOTAS.items():
            strata[name] = []
            for _ in range(quota):
                n += 1
                oid = f"plain-{_pad(n)}"
                self._card(oid, f"Plain Card {n}", land=name == "laender", creature=n % 2 == 0)
                strata[name].append(oid)
                cards.append({"oracle_id": oid, "card": f"Plain Card {n}", "stratum": name})
        self.draw = {
            "schema": "rating-v4-pilot-draw-1",
            "seed": SEED,
            "strata": strata,
            "cards": cards,
        }
        self.anchors = self._anchors()
        self.guide_calls: list[tuple[tuple[str, ...], tuple[str, ...]]] = []
        self.template = tmp / "template.md"
        self.template.write_text(
            "Chunk of <C> cards.\nFolder: <RATER_DIR>\nInput: <RATER_DIR>/v4_input.jsonl\n",
            encoding="utf-8",
        )
        self.schema = tmp / "schema.json"
        self.schema.write_text('{"title": "synthetic schema"}\n', encoding="utf-8")

    def _card(self, oid: str, name: str, land: bool, creature: bool) -> None:
        self.facts[oid] = {
            "oracle_id": oid, "name": name, "is_land_front": land, "is_creature_front": creature,
        }  # fmt: skip
        self.blocks[oid] = f"CARD: {name}\noracle_id: {oid}\nText of {name}."

    def _anchors(self) -> dict[str, Any]:
        rows: dict[str, Any] = {}
        spell: dict[str, list[dict[str, Any]]] = {"E": [], "F": []}
        land: dict[str, list[dict[str, Any]]] = {"E": [], "F": []}

        def add(name: str, kind: str, kinds: tuple[str, str]) -> None:
            oid = f"anchor-{len(rows) + 1:03d}"
            land_front = kind == "land"
            self._card(oid, name, land=land_front, creature=not land_front)
            rows[name] = {"kind": kind, "oracle_id": oid, "rows": {"E": 40, "F": 55}}
            table = land if land_front else spell
            for crit, k in zip(("E", "F"), kinds, strict=True):
                table[crit].append(
                    {"card": name, "kind": k, "value": rows[name]["rows"][crit], "why": "x"}
                )

        for i in range(6):
            add(f"Old Spell {i}", "spell", ("v1_consensus", "v1_fixed"))
        add("Mixed Spell", "spell", ("v4_consensus", "v1_fixed"))
        for i in range(8):
            add(f"New Spell {i}", "spell", ("v4_consensus", "v4_consensus"))
        for i in range(3):
            add(f"Old Land {i}", "land", ("v1_consensus", "v2_proposal"))
        add("New Land 0", "land", ("v4_consensus", "v4_consensus"))
        return {"schema": "rating-v4-anchors-1", "rows": rows, "spell": spell, "land": land}

    def renderer(self, exclude: Iterable[str] = (), struck: Iterable[str] = ()) -> str:
        ex, st = tuple(sorted(exclude)), tuple(sorted(struck))
        self.guide_calls.append((ex, st))
        shown = sorted(set(self.anchors["rows"]) - set(ex))
        return FIXED_TEXT + "Anchors: " + "; ".join(shown) + f"\nstruck count {len(st)}\n"

    def build(self, phase: str, tag: str, **kw: Any) -> dict[str, Any]:
        kw.setdefault("guide_renderer", self.renderer)
        kw.setdefault("instructions_template", self.template)
        kw.setdefault("schema_path", self.schema)
        return bi.build_phase(
            phase,
            self.draw,
            self.anchors,
            bi.CardData(self.facts, self.blocks),
            inputs_out=self.tmp / tag / "inputs",
            rater_root=self.tmp / tag / "raters",
            analyst_out=self.tmp / tag / "analyst",
            **kw,
        )

    def manifest(self, tag: str, phase: str) -> dict[str, Any]:
        return json.loads(
            (self.tmp / tag / "inputs" / f"v4_manifest_{phase}.json").read_text("utf-8")
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _expected_anchors(w: World) -> dict[str, list[str]]:
    """The anchor draw computed here from the rule in the brief, not through the builder."""
    kinds: dict[str, set[str]] = {}
    for table in ("spell", "land"):
        for rows in w.anchors[table].values():
            for r in rows:
                kinds.setdefault(r["card"], set()).add(r["kind"])
    new = {n for n, k in kinds.items() if k == {"v4_consensus"}}
    rows = w.anchors["rows"]
    pick = lambda names: sorted(rows[n]["oracle_id"] for n in names)  # noqa: E731
    old_spells = pick(n for n in rows if rows[n]["kind"] == "spell" and n not in new)
    old_lands = pick(n for n in rows if rows[n]["kind"] == "land" and n not in new)
    new_spells = pick(n for n in rows if rows[n]["kind"] == "spell" and n in new)
    rng = random.Random(20261128)
    return {
        "old_spells": sorted(rng.sample(old_spells, 3)),
        "old_lands": sorted(rng.sample(old_lands, 2)),
        "new_spells": sorted(rng.sample(new_spells, 5)),
    }


def _anchor_ids(man: dict[str, Any]) -> list[str]:
    return sorted(o for o, c in man["karten"].items() if c["anker"] is not None)


# ---------------------------------------------------------------- contract against the loaders


@pytest.mark.parametrize("with_x", [False, True])
def test_manifest_passes_the_eval_loaders(
    world: World, monkeypatch: pytest.MonkeyPatch, with_x: bool
) -> None:
    summary = world.build("pilot_a", "a", with_x=with_x)
    man_path = world.tmp / "a" / "inputs" / "v4_manifest_pilot_a.json"
    assert summary["manifest_sha256"] == _hex(man_path)
    monkeypatch.setitem(ev.PINNED_MANIFEST_SHA256, "pilot_a", _hex(man_path))
    man = ev.load_manifest(man_path, "pilot_a")
    assert [ch["k"] for ch in man["chargen"]] == [1, 2, 3, 4, 5, 6]
    rater_dir = world.tmp / "a" / "outputs"
    rater_dir.mkdir()
    sums = world.tmp / "a" / "SUMS"
    sums.write_text("", encoding="utf-8")
    paths = ev.PhasePaths(man_path, world.tmp / "a" / "inputs", rater_dir, sums)
    stage = ev.load_stage(paths, "pilot_a")
    assert stage.raters == (("A", "B", "C", "X") if with_x else ("A", "B", "C"))
    assert len(stage.in_hashes) == len(man["dateien"]) > 0


def test_manifest_is_written_with_the_fixed_dump_call(world: World) -> None:
    world.build("pilot_a", "a")
    text = (world.tmp / "a" / "inputs" / "v4_manifest_pilot_a.json").read_text("utf-8")
    man = json.loads(text)
    assert text == json.dumps(man, sort_keys=True, ensure_ascii=False, indent=1) + "\n"
    assert man["schema"] == "rating-v4-manifest-1"
    assert man["phase"] == "pilot_a"


def test_dateien_name_exactly_the_published_files(world: World) -> None:
    world.build("pilot_a", "a")
    man = world.manifest("a", "pilot_a")
    inputs = world.tmp / "a" / "inputs"
    want = {"GUIDE_v4.md", "v4_rater_instructions.md", "output_schema_v4.json"}
    want |= {f"v4_guide_pilot_a_{k}.md" for k in range(1, 7)}
    want |= {f"v4_input_pilot_a_{k}_{r}.jsonl" for k in range(1, 7) for r in "ABC"}
    assert set(man["dateien"]) == want
    assert all(_hex(inputs / n) == h for n, h in man["dateien"].items())
    assert len(man["dateien"]) == len(want) == 3 + 6 + 18


# ---------------------------------------------------------------- determinism


def test_two_builds_are_byte_identical_but_folder_names_differ(world: World) -> None:
    world.build("pilot_a", "one", with_x=True)
    world.build("pilot_a", "two", with_x=True)
    one, two = world.tmp / "one" / "inputs", world.tmp / "two" / "inputs"
    names = sorted(p.name for p in one.iterdir())
    assert names == sorted(p.name for p in two.iterdir())
    assert len(names) == 1 + 3 + 6 + 24
    assert [(one / n).read_bytes() for n in names] == [(two / n).read_bytes() for n in names]
    f1 = sorted(p.name for p in (world.tmp / "one" / "raters").iterdir())
    f2 = sorted(p.name for p in (world.tmp / "two" / "raters").iterdir())
    assert len(f1) == len(f2) == 24
    assert set(f1).isdisjoint(f2)
    assert all(re.fullmatch(r"[0-9a-f]{16}", n) for n in f1 + f2)


# ---------------------------------------------------------------- chunks and anchors


def test_six_chunks_of_fifteen_plus_four_anchors(world: World) -> None:
    world.build("pilot_a", "a")
    man = world.manifest("a", "pilot_a")
    assert len(man["chargen"]) == 6
    anchor_ids = set(_anchor_ids(man))
    assert len(anchor_ids) == 10
    for ch in man["chargen"]:
        plain, anch = ch["karten"][:15], ch["karten"][15:]
        assert len(ch["karten"]) == 19 <= ev.MAX_CHUNK_CARDS
        assert plain == sorted(plain) and anch == sorted(anch)
        assert set(anch) <= anchor_ids and not set(plain) & anchor_ids
        assert sum(1 for o in anch if man["karten"][o]["art"] == "land") == 1
        assert sum(1 for o in anch if man["karten"][o]["art"] != "land") == 3
        assert len(set(anch)) == 4
    plain_all = [o for ch in man["chargen"] for o in ch["karten"][:15]]
    assert sorted(plain_all) == sorted(c["oracle_id"] for c in world.draw["cards"])
    assert len(plain_all) == len(set(plain_all)) == 90


def test_each_anchor_appears_at_least_twice_and_counts_fit(world: World) -> None:
    world.build("pilot_a", "a")
    man = world.manifest("a", "pilot_a")
    from collections import Counter

    counts = Counter(o for ch in man["chargen"] for o in ch["karten"][15:])
    spells = {o: n for o, n in counts.items() if man["karten"][o]["art"] != "land"}
    lands = {o: n for o, n in counts.items() if man["karten"][o]["art"] == "land"}
    assert len(spells) == 8 and len(lands) == 2
    assert sum(spells.values()) == 18 and min(spells.values()) >= 2 and max(spells.values()) == 3
    assert sorted(lands.values()) == [3, 3]
    assert sum(1 for n in spells.values() if n == 3) == 2


def test_anchor_draw_is_exact_for_the_fixed_seed(world: World) -> None:
    world.build("pilot_a", "a")
    man = world.manifest("a", "pilot_a")
    want = _expected_anchors(world)
    got = _anchor_ids(man)
    assert got == sorted(want["old_spells"] + want["old_lands"] + want["new_spells"])
    assert len(got) == 10
    by_satz = {
        s: {o for o in got if man["karten"][o]["anker"]["satz"] == s} for s in ("alt", "neu")
    }
    assert by_satz["alt"] == set(want["old_spells"] + want["old_lands"])
    assert by_satz["neu"] == set(want["new_spells"])
    rows = world.anchors["rows"]
    by_id = {v["oracle_id"]: (n, v) for n, v in rows.items()}
    first = man["karten"][got[0]]
    assert first["card"] == by_id[got[0]][0]
    assert first["anker"]["zeilen"] == by_id[got[0]][1]["rows"]
    assert all(man["karten"][o]["schicht"] == "anker" for o in got)


def test_mixed_card_is_old_and_anchor_set_is_same_for_both_phases(world: World) -> None:
    world.build("pilot_a", "a")
    world.build("pilot_b", "b")
    assert _anchor_ids(world.manifest("a", "pilot_a")) == _anchor_ids(
        world.manifest("b", "pilot_b")
    )
    sets = bi.choose_anchors(world.anchors)
    assert "Mixed Spell" not in [a["card"] for a in sets if a["satz"] == "neu"]
    assert [a["satz"] for a in sets].count("neu") == 5


def test_anchor_chunk_placement_is_valid_in_both_phases(world: World) -> None:
    for phase, tag in (("pilot_a", "a"), ("pilot_b", "b")):
        world.build(phase, tag)
        man = world.manifest(tag, phase)
        per_chunk = [ch["karten"][15:] for ch in man["chargen"]]
        assert all(len(set(a)) == 4 for a in per_chunk)
        assert len(per_chunk) == 6


def test_phases_share_cards_and_anchors_but_differ_in_composition(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.build("pilot_a", "a")
    world.build("pilot_b", "b")
    man_a, man_b = world.manifest("a", "pilot_a"), world.manifest("b", "pilot_b")
    ev.check_stage_pair(man_a, man_b)
    plain = lambda man: sorted(o for o, c in man["karten"].items() if c["anker"] is None)  # noqa: E731
    assert plain(man_a) == plain(man_b) and len(plain(man_a)) == 90
    split = lambda man: [frozenset(ch["karten"][:15]) for ch in man["chargen"]]  # noqa: E731
    assert split(man_a) != split(man_b)
    assert sum(1 for x, y in zip(split(man_a), split(man_b), strict=True) if x == y) == 0
    inputs_a = world.tmp / "a" / "inputs" / "v4_input_pilot_a_1_A.jsonl"
    assert inputs_a.exists()
    assert "v4_input_pilot_b_1_A.jsonl" in man_b["dateien"]


def test_twin_pairs_are_split_across_chunks_and_numbered(world: World) -> None:
    world.build("pilot_a", "a")
    world.build("pilot_b", "b")
    twins = world.draw["strata"]["zwillinge"]
    assert len(twins) == 6
    for tag, phase in (("a", "pilot_a"), ("b", "pilot_b")):
        man = world.manifest(tag, phase)
        chunk_of = {o: ch["k"] for ch in man["chargen"] for o in ch["karten"]}
        pairs = [(twins[0], twins[1]), (twins[2], twins[3]), (twins[4], twins[5])]
        assert all(chunk_of[x] != chunk_of[y] for x, y in pairs)
        assert [man["karten"][o]["paar"] for o in twins] == [1, 1, 2, 2, 3, 3]
        assert all(man["karten"][o]["schicht"] == "zwillinge" for o in twins)


def test_schicht_and_art_of_plain_cards(world: World) -> None:
    world.build("pilot_a", "a")
    man = world.manifest("a", "pilot_a")
    stratum = {c["oracle_id"]: c["stratum"] for c in world.draw["cards"]}
    for o, s in stratum.items():
        assert man["karten"][o]["schicht"] == s
        f = world.facts[o]
        art = (
            "land"
            if f["is_land_front"]
            else ("kreatur" if f["is_creature_front"] else "nicht_kreatur")
        )
        assert man["karten"][o]["art"] == art
        assert man["karten"][o]["anker"] is None
        assert man["karten"][o]["card"] == f["name"]
    assert len(stratum) == 90


# ---------------------------------------------------------------- order and input files


def test_raters_have_own_orders_on_the_same_chunk_cards(world: World) -> None:
    world.build("pilot_a", "a", with_x=True)
    man = world.manifest("a", "pilot_a")
    differ = sum(1 for ch in man["chargen"] if ch["reihenfolge"]["A"] != ch["reihenfolge"]["B"])
    assert differ >= 5
    for ch in man["chargen"]:
        assert set(ch["reihenfolge"]) == {"A", "B", "C", "X"}
        assert all(sorted(order) == sorted(ch["karten"]) for order in ch["reihenfolge"].values())
        assert ch["eingabe"]["X"] == f"v4_input_pilot_a_{ch['k']}_X.jsonl"
    rng = random.Random(SEED + 1)
    first = man["chargen"][0]
    perm = list(first["karten"])
    rng.shuffle(perm)
    assert first["reihenfolge"]["A"] == perm


def test_pilot_b_composition_seed_is_offset_by_one_hundred(world: World) -> None:
    world.build("pilot_b", "b")
    man = world.manifest("b", "pilot_b")
    perm = list(man["chargen"][0]["karten"])
    random.Random(SEED + 100 + 2).shuffle(perm)
    assert man["chargen"][0]["reihenfolge"]["B"] == perm


def test_input_rows_match_the_manifest_order_and_hold_only_four_keys(world: World) -> None:
    world.build("pilot_a", "a", with_x=True)
    man = world.manifest("a", "pilot_a")
    checked = 0
    for ch in man["chargen"]:
        for r, name in ch["eingabe"].items():
            lines = (world.tmp / "a" / "inputs" / name).read_text("utf-8").splitlines()
            rows = [json.loads(x) for x in lines]
            assert [x["seq"] for x in rows] == list(range(1, 20))
            assert [x["oracle_id"] for x in rows] == ch["reihenfolge"][r]
            assert all(list(x) == ["seq", "oracle_id", "card", "card_block"] for x in rows)
            assert all(x["card_block"] == world.blocks[x["oracle_id"]] for x in rows)
            assert all(x["card"] == world.facts[x["oracle_id"]]["name"] for x in rows)
            checked += 1
    assert checked == 24


# ---------------------------------------------------------------- leave-one-out


def test_chunk_guide_drops_exactly_the_chunks_anchor_names(world: World) -> None:
    world.build("pilot_a", "a")
    man = world.manifest("a", "pilot_a")
    all_anchor_names = set(world.anchors["rows"])
    for ch in man["chargen"]:
        text = (world.tmp / "a" / "inputs" / f"v4_guide_pilot_a_{ch['k']}.md").read_text("utf-8")
        own = {man["karten"][o]["card"] for o in ch["karten"][15:]}
        shown = set(re.search(r"Anchors: (.*)", text).group(1).split("; "))  # type: ignore[union-attr]
        assert shown == all_anchor_names - own
        assert len(own) == 4 and FIXED_TEXT in text
    base = (world.tmp / "a" / "inputs" / "GUIDE_v4.md").read_text("utf-8")
    assert all(n in base for n in all_anchor_names)


def test_guide_leak_of_a_chunk_card_raises(world: World) -> None:
    def leaky(exclude: Iterable[str] = (), struck: Iterable[str] = ()) -> str:
        return FIXED_TEXT + "see Plain Card 7 and the rest.\n"

    with pytest.raises(ValueError, match="Plain Card 7"):
        world.build("pilot_a", "a", guide_renderer=leaky)


def test_guide_check_is_whole_word_and_allows_the_commander(world: World) -> None:
    def prose(exclude: Iterable[str] = (), struck: Iterable[str] = ()) -> str:
        return (
            f"{COMMANDER} leads. Plain Card 700 and plain card 7000 are no cards of this chunk.\n"
        )

    # "Plain Card 7" and "Plain Card 70" only occur inside longer numbers: no whole-word hit
    world.build("pilot_a", "a", guide_renderer=prose)
    assert (world.tmp / "a" / "inputs" / "v4_guide_pilot_a_1.md").exists()
    assert bi.name_hits(["Card"], "a card here") == ["Card"]
    assert bi.name_hits(["Opt"], "an optional card") == []
    assert bi.name_hits(["Tethermage's Advantage"], "x tethermage's advantage.") == [
        "Tethermage's Advantage"
    ]
    # a possessive, a quoted name and the face of a double-faced card are hits as well
    assert bi.name_hits(["Sol Ring"], "the Sol Ring's job") == ["Sol Ring"]
    assert bi.name_hits(["Sol Ring"], "the card 'Sol Ring' here") == ["Sol Ring"]
    assert bi.name_hits(["Front Face // Back Face"], "only the back face is meant") == [
        "Front Face // Back Face"
    ]
    assert bi.name_hits(["Front Face // Back Face"], "a front faced idea") == []


def test_leaking_anchor_in_the_guide_raises(world: World) -> None:
    def ignores_exclude(exclude: Iterable[str] = (), struck: Iterable[str] = ()) -> str:
        return FIXED_TEXT + "; ".join(sorted(world.anchors["rows"])) + "\n"

    with pytest.raises(ValueError, match="guide"):
        world.build("pilot_a", "a", guide_renderer=ignores_exclude)


# ---------------------------------------------------------------- rater folders and analyst files


def test_rater_folders_hold_exactly_four_files(world: World) -> None:
    world.build("pilot_a", "a")
    root = world.tmp / "a" / "raters"
    folders = sorted(p for p in root.iterdir())
    assert len(folders) == 18
    want = {"GUIDE_v4.md", "v4_rater_instructions.md", "output_schema_v4.json", "v4_input.jsonl"}
    assert all(p.is_dir() and {q.name for q in p.iterdir()} == want for p in folders)
    assert not [q for p in folders for q in p.rglob("*") if q.is_dir()]
    assert list(root.glob("*.*")) == []


def test_rater_folder_files_are_the_chunk_files_and_the_filled_instructions(world: World) -> None:
    world.build("pilot_a", "a")
    inst = json.loads((world.tmp / "a" / "analyst" / "instances_pilot_a.json").read_text("utf-8"))
    man = world.manifest("a", "pilot_a")
    entry = inst["instanzen"]["B:3"]
    folder = Path(entry["ordner"])
    assert folder.parent == (world.tmp / "a" / "raters").resolve()
    inputs = world.tmp / "a" / "inputs"
    assert (folder / "GUIDE_v4.md").read_bytes() == (inputs / "v4_guide_pilot_a_3.md").read_bytes()
    assert (folder / "v4_input.jsonl").read_bytes() == (
        inputs / man["chargen"][2]["eingabe"]["B"]
    ).read_bytes()
    assert (folder / "output_schema_v4.json").read_bytes() == world.schema.read_bytes()
    text = (folder / "v4_rater_instructions.md").read_text("utf-8")
    assert text == f"Chunk of 19 cards.\nFolder: {folder}\nInput: {folder}/v4_input.jsonl\n"
    assert "<RATER_DIR>" not in text
    assert entry["dateien"] == {p.name: _hex(p) for p in folder.iterdir()}
    prompt = f"Read {folder}/v4_rater_instructions.md and follow it."
    assert entry["startprompt"] == prompt
    assert entry["startprompt_sha256"] == hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    # the rater writes a neutral file name; the analyst files it under the name the evaluator reads
    assert entry["ausgabedatei"] == f"{folder}/v4_output.jsonl"
    assert entry["ablage"] == "v4_output_B_3.jsonl"
    assert not [p for p in folder.iterdir() if p.name.startswith("v4_output")]


def test_instances_prompts_and_folder_names_cover_every_instance(world: World) -> None:
    summary = world.build("pilot_a", "a", with_x=True)
    analyst = world.tmp / "a" / "analyst"
    inst = json.loads((analyst / "instances_pilot_a.json").read_text("utf-8"))
    keys = {f"{r}:{k}" for r in "ABCX" for k in range(1, 7)}
    assert set(inst["instanzen"]) == keys
    assert inst["manifest_sha256"] == summary["manifest_sha256"]
    folders = [e["ordner"] for e in inst["instanzen"].values()]
    assert len(set(folders)) == 24
    assert all(re.fullmatch(r"[0-9a-f]{16}", Path(f).name) for f in folders)
    lines = (analyst / "prompts_pilot_a.txt").read_text("utf-8").splitlines()
    assert len(lines) == 24
    assert all(e["startprompt"] in lines for e in inst["instanzen"].values())
    assert not list((world.tmp / "a" / "raters").rglob("instances*")) and not list(
        (world.tmp / "a" / "raters").rglob("*manifest*")
    )


def test_folder_names_do_not_come_from_a_seed(world: World) -> None:
    random.seed(1)
    world.build("pilot_a", "one")
    random.seed(1)
    world.build("pilot_a", "two")
    a = {p.name for p in (world.tmp / "one" / "raters").iterdir()}
    b = {p.name for p in (world.tmp / "two" / "raters").iterdir()}
    assert a and b and a.isdisjoint(b)


# ---------------------------------------------------------------- struck anchors


def test_struck_anchors_are_flagged_and_passed_to_the_renderer(world: World) -> None:
    ids = _expected_anchors(world)
    rows = world.anchors["rows"]
    by_id = {v["oracle_id"]: n for n, v in rows.items()}
    names = sorted(by_id[o] for o in (ids["new_spells"][0], ids["old_lands"][0]))
    world.build("pilot_a", "a", struck=names)
    man = world.manifest("a", "pilot_a")
    flagged = sorted(
        c["card"] for c in man["karten"].values() if c["anker"] and c["anker"].get("gestrichen")
    )
    assert flagged == names
    unflagged = [c for c in man["karten"].values() if c["anker"] and c["card"] not in names]
    assert len(unflagged) == 8 and all("gestrichen" not in c["anker"] for c in unflagged)
    assert world.guide_calls and all(st == tuple(names) for _, st in world.guide_calls)


def test_struck_file_is_read_by_the_cli_and_limited_to_three(world: World) -> None:
    names = ["Old Spell 0", "Old Spell 1", "Old Spell 2", "Old Spell 3"]
    path = world.tmp / "struck.json"
    path.write_text(json.dumps({"struck": names}), encoding="utf-8")
    with pytest.raises(ValueError, match="at most 3"):
        bi.read_struck(path)
    path.write_text(json.dumps({"struck": names[:3]}), encoding="utf-8")
    assert bi.read_struck(path) == names[:3]
    with pytest.raises(ValueError, match="at most 3"):
        world.build("pilot_a", "a", struck=names)


def test_unknown_struck_name_is_refused(world: World) -> None:
    with pytest.raises(ValueError, match="No Such Anchor"):
        world.build("pilot_a", "a", struck=["No Such Anchor"])


# ---------------------------------------------------------------- optional X


def test_x_is_optional(world: World) -> None:
    world.build("pilot_a", "plain")
    world.build("pilot_a", "withx", with_x=True)
    plain, withx = world.manifest("plain", "pilot_a"), world.manifest("withx", "pilot_a")
    assert all(set(ch["reihenfolge"]) == {"A", "B", "C"} for ch in plain["chargen"])
    assert all(set(ch["eingabe"]) == {"A", "B", "C"} for ch in plain["chargen"])
    assert all(set(ch["reihenfolge"]) == {"A", "B", "C", "X"} for ch in withx["chargen"])
    assert not list((world.tmp / "plain" / "inputs").glob("*_X.jsonl"))
    assert len(list((world.tmp / "withx" / "inputs").glob("*_X.jsonl"))) == 6
    for r in "ABC":
        assert [c["reihenfolge"][r] for c in plain["chargen"]] == [
            c["reihenfolge"][r] for c in withx["chargen"]
        ]


# ---------------------------------------------------------------- refusals


def test_draw_with_other_than_ninety_cards_is_refused(world: World) -> None:
    world.draw["strata"]["schwer"].pop()
    world.draw["cards"].pop()
    with pytest.raises(ValueError, match="90"):
        world.build("pilot_a", "a")


def test_draw_with_a_duplicate_card_is_refused(world: World) -> None:
    strata = world.draw["strata"]
    strata["schwer"][0] = strata["grenz"][0]
    with pytest.raises(ValueError, match="90 distinct"):
        world.build("pilot_a", "a")


def test_drawn_anchor_card_is_refused(world: World) -> None:
    anchor_id = next(iter(world.anchors["rows"].values()))["oracle_id"]
    world.draw["strata"]["schwer"][0] = anchor_id
    with pytest.raises(ValueError, match="anchor"):
        world.build("pilot_a", "a")


def test_draw_card_without_facts_is_refused(world: World) -> None:
    del world.facts[world.draw["strata"]["schwer"][0]]
    with pytest.raises(ValueError, match="facts"):
        world.build("pilot_a", "a")


def test_card_without_block_is_refused(world: World) -> None:
    del world.blocks[world.draw["strata"]["grenz"][0]]
    with pytest.raises(ValueError, match="block"):
        world.build("pilot_a", "a")


def test_wrong_draw_schema_and_phase_are_refused(world: World) -> None:
    with pytest.raises(ValueError, match="phase"):
        world.build("pilot_c", "a")
    world.draw["schema"] = "other"
    with pytest.raises(ValueError, match="schema"):
        world.build("pilot_a", "b")


@pytest.mark.parametrize(
    ("drop", "need"),
    [("Old Spell", "old spells"), ("Old Land", "old lands"), ("New Spell", "new")],
)
def test_too_few_anchors_of_a_class_are_refused(world: World, drop: str, need: str) -> None:
    rows = world.anchors["rows"]
    keep = {n: v for n, v in rows.items() if not n.startswith(drop)}
    removed = len(rows) - len(keep)
    assert removed > 0
    world.anchors["rows"] = keep
    # leave 1 old spell (the mixed card is old too), 1 old land, 4 new spells
    if drop == "Old Spell":
        world.anchors["rows"].pop("Mixed Spell")
        world.anchors["rows"]["Old Spell 0"] = rows["Old Spell 0"]
        world.anchors["rows"]["Old Spell 1"] = rows["Old Spell 1"]
    elif drop == "Old Land":
        world.anchors["rows"]["Old Land 0"] = rows["Old Land 0"]
    else:
        for i in range(4):
            world.anchors["rows"][f"New Spell {i}"] = rows[f"New Spell {i}"]
    with pytest.raises(ValueError, match=need):
        world.build("pilot_a", "a")


def test_anchor_without_kinds_is_refused(world: World) -> None:
    world.anchors["spell"]["E"] = [
        r for r in world.anchors["spell"]["E"] if r["card"] != "Old Spell 0"
    ]
    world.anchors["spell"]["F"] = [
        r for r in world.anchors["spell"]["F"] if r["card"] != "Old Spell 0"
    ]
    with pytest.raises(ValueError, match="Old Spell 0"):
        world.build("pilot_a", "a")


def test_template_without_the_folder_placeholder_is_refused(world: World) -> None:
    world.template.write_text("no placeholder here <R>\n", encoding="utf-8")
    with pytest.raises(ValueError, match="RATER_DIR"):
        world.build("pilot_a", "a")


def test_rater_root_must_not_sit_in_or_around_an_analyst_folder(world: World) -> None:
    base = world.tmp / "x"
    with pytest.raises(ValueError, match="rater"):
        bi.build_phase(
            "pilot_a", world.draw, world.anchors, bi.CardData(world.facts, world.blocks),
            inputs_out=base / "in", rater_root=base / "analyst" / "raters", analyst_out=base / "analyst",
            guide_renderer=world.renderer, instructions_template=world.template, schema_path=world.schema,
        )  # fmt: skip
    with pytest.raises(ValueError, match="rater"):
        bi.build_phase(
            "pilot_a", world.draw, world.anchors, bi.CardData(world.facts, world.blocks),
            inputs_out=base / "in", rater_root=base / "r", analyst_out=base / "r" / "analyst",
            guide_renderer=world.renderer, instructions_template=world.template, schema_path=world.schema,
        )  # fmt: skip
    assert not (base / "r").exists()


def test_composition_that_cannot_place_anchors_raises(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bi, "PLACEMENT_TRIES", 0)
    with pytest.raises(ValueError, match="anchor placement"):
        world.build("pilot_a", "a")


# ---------------------------------------------------------------- command line


def test_cli_builds_prints_the_manifest_hash_and_reads_struck(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = world.tmp / "repo"
    anchors_dir = repo / "data" / "research" / "chulane_rubric_v4_20261204"
    anchors_dir.mkdir(parents=True)
    (anchors_dir / "anchors_v4.json").write_text(json.dumps(world.anchors), encoding="utf-8")
    draw = world.tmp / "draw.json"
    draw.write_text(json.dumps(world.draw), encoding="utf-8")
    struck = world.tmp / "struck.json"
    struck.write_text(json.dumps({"struck": ["Old Spell 0"]}), encoding="utf-8")
    kit = bi.GuideKit(world.renderer, world.template, world.schema)
    out = world.tmp / "cli"
    code = bi.main(
        [
            "build", "--phase", "pilot_b", "--draw", str(draw), "--repo", str(repo),
            "--inputs-out", str(out / "in"), "--rater-root", str(out / "raters"),
            "--analyst-out", str(out / "an"), "--struck", str(struck), "--with-x",
        ],
        card_data=bi.CardData(world.facts, world.blocks),
        guide_kit=kit,
    )  # fmt: skip
    assert code == 0
    printed = capsys.readouterr().out
    man_path = out / "in" / "v4_manifest_pilot_b.json"
    assert _hex(man_path) in printed
    assert (out / "an" / "prompts_pilot_b.txt").exists()
    man = json.loads(man_path.read_text("utf-8"))
    assert "X" in man["chargen"][0]["reihenfolge"]


def test_cli_has_no_threshold_or_seed_options() -> None:
    parser = bi.build_parser()
    text = parser.format_help() + "".join(
        a.format_help() for act in parser._actions if hasattr(act, "choices") and act.choices
        for a in act.choices.values()
    )  # fmt: skip
    assert "--phase" in text and "--with-x" in text
    assert "seed" not in text.lower() and "threshold" not in text.lower()


def test_commander_name_is_allowed_in_the_guide_but_a_bare_card_name_is_not(world: World) -> None:
    oid = world.draw["strata"]["schwer"][0]
    world.facts[oid] = {**world.facts[oid], "name": "Teller of Tales"}

    def commander_only(exclude: Iterable[str] = (), struck: Iterable[str] = ()) -> str:
        return f"Commander: {COMMANDER}.\n"

    def bare(exclude: Iterable[str] = (), struck: Iterable[str] = ()) -> str:
        return f"Commander: {COMMANDER}. Not Teller of Tales alone? Teller of Tales.\n"

    world.build("pilot_a", "ok", guide_renderer=commander_only)
    assert (world.tmp / "ok" / "inputs" / "v4_guide_pilot_a_1.md").exists()
    with pytest.raises(ValueError, match="Teller of Tales"):
        world.build("pilot_a", "bad", guide_renderer=bare)
