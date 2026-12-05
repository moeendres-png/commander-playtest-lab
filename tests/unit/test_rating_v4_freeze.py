"""The frozen v4 pilot (Freeze PR, Refs #2108, plan section 5 and 13): the one seeded draw, the two
manifests and the hash pins. Reads only committed files; the rebuild test needs the card pool and
reports NOT RUN (never a pass) where the pool cannot be built."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

import rating_v4_eval as ev  # noqa: E402
import rating_v4_inputs as bi  # noqa: E402

V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
PILOT = V4 / "pilot"
DRAW = PILOT / "pilot_draw_v4.json"
# Merge commit of the last PR before the Freeze PR that changes class rules, selection script,
# guide or anchor set: PR-B2 (#2114). Seed = int(sha[:8], 16) (plan section 5).
SEED_SOURCE_SHA = "850578a668ef54638a65641be0bb0af2aa28383d"
SEED = 2231728294
PHASE_DIR = {"pilot_a": PILOT / "pilot_a_inputs", "pilot_b": PILOT / "pilot_b_inputs"}


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sp = _load("select_pilot_v4_freeze", V4 / "scripts/select_pilot_v4.py")
gd = _load("build_guide_v4_freeze", V4 / "scripts/build_guide_v4.py")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest(phase: str) -> dict:
    return json.loads((PHASE_DIR[phase] / f"v4_manifest_{phase}.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def draw() -> dict:
    return json.loads(DRAW.read_text("utf-8"))


# ---------------------------------------------------------------- the draw


def test_the_seed_is_the_first_eight_hex_digits_of_the_pr_b2_merge_commit(draw: dict) -> None:
    assert len(SEED_SOURCE_SHA) == 40
    assert sp.seed_from_sha(SEED_SOURCE_SHA) == SEED == draw["seed"]
    assert draw["schema"] == sp.SCHEMA_DRAW


def test_the_committed_draw_is_what_the_selection_script_gives_for_that_seed(draw: dict) -> None:
    classes = json.loads((V4 / "pilot_classes_v4.json").read_text("utf-8"))
    assert sp.draw(classes, SEED) == draw
    assert len(draw["cards"]) == 90
    assert Counter(c["stratum"] for c in draw["cards"]) == {
        "kaum_fair": 6, "FM1": 8, "FM2": 3, "FM3": 4, "zwillinge": 6, "laender": 10,
        "spitze": 8, "grenz": 14, "kontrolle": 20, "schwer": 11,
    }  # fmt: skip


def test_no_drawn_card_is_an_anchor(draw: dict) -> None:
    anchors = json.loads((V4 / "anchors_v4.json").read_text("utf-8"))
    anchor_ids = {a["oracle_id"] for a in anchors["rows"].values()}
    assert len(anchor_ids) == 61
    assert not anchor_ids & {c["oracle_id"] for c in draw["cards"]}


# ---------------------------------------------------------------- manifests and pins


def test_the_pins_are_the_hashes_of_the_committed_manifests() -> None:
    assert set(ev.PINNED_MANIFEST_SHA256) == {"pilot_a", "pilot_b"}
    for phase, folder in PHASE_DIR.items():
        manifest = folder / f"v4_manifest_{phase}.json"
        assert _sha(manifest) == ev.PINNED_MANIFEST_SHA256[phase], phase


@pytest.mark.parametrize("phase", ["pilot_a", "pilot_b"])
def test_every_file_of_a_phase_folder_is_listed_in_its_manifest_with_its_hash(phase: str) -> None:
    folder = PHASE_DIR[phase]
    man = _manifest(phase)
    on_disk = {p.name for p in folder.iterdir()} - {f"v4_manifest_{phase}.json"}
    assert on_disk == set(man["dateien"])
    assert on_disk
    for name, digest in man["dateien"].items():
        assert _sha(folder / name) == digest, name


@pytest.mark.parametrize("phase", ["pilot_a", "pilot_b"])
def test_manifest_has_100_cards_six_chunks_of_19_and_ten_hidden_anchors(
    phase: str, draw: dict
) -> None:
    man = _manifest(phase)
    drawn = {c["oracle_id"] for c in draw["cards"]}
    anchors = {o for o, v in man["karten"].items() if v["anker"]}
    assert len(man["karten"]) == 100 and len(anchors) == 10
    assert set(man["karten"]) - anchors == drawn
    assert [len(c["karten"]) for c in man["chargen"]] == [19] * 6
    sets = Counter(a["anker"]["satz"] for a in map(man["karten"].get, anchors))
    assert sets == {"alt": 5, "neu": 5}
    kinds = Counter(man["karten"][o]["art"] for o in anchors)
    assert kinds["land"] == 2 and sum(kinds.values()) == 10
    placed = Counter(o for c in man["chargen"] for o in c["karten"] if o in anchors)
    assert set(placed) == anchors and min(placed.values()) >= 2
    for c in man["chargen"]:
        assert len(set(c["karten"])) == 19
        for r, order in c["reihenfolge"].items():
            assert sorted(order) == sorted(c["karten"]), r
    assert not any(v["anker"].get("gestrichen") for v in man["karten"].values() if v["anker"])


def test_only_the_first_pilot_has_rater_x_and_the_retest_has_another_composition() -> None:
    a, b = _manifest("pilot_a"), _manifest("pilot_b")
    assert all(set(c["reihenfolge"]) == {"A", "B", "C", "X"} for c in a["chargen"])
    assert all(set(c["reihenfolge"]) == {"A", "B", "C"} for c in b["chargen"])
    plain_a = {o for o, v in a["karten"].items() if not v["anker"]}
    plain_b = {o for o, v in b["karten"].items() if not v["anker"]}
    assert plain_a == plain_b  # the retest rates the same 90 cards
    anchors_a = {o for o, v in a["karten"].items() if v["anker"]}
    assert anchors_a == {o for o, v in b["karten"].items() if v["anker"]}
    chunks_a = sorted(sorted(c["karten"]) for c in a["chargen"])
    chunks_b = sorted(sorted(c["karten"]) for c in b["chargen"])
    assert chunks_a != chunks_b  # another composition (seed + 100)
    twins = {}
    for o, v in a["karten"].items():
        if v.get("paar"):
            twins.setdefault(v["paar"], []).append(o)
    assert len(twins) == 3
    for man in (a, b):
        chunk_of = {o: c["k"] for c in man["chargen"] for o in c["karten"]}
        assert all(chunk_of[x] != chunk_of[y] for x, y in twins.values())


def test_the_orders_of_the_raters_differ() -> None:
    man = _manifest("pilot_a")
    differing = 0
    for c in man["chargen"]:
        orders = c["reihenfolge"]
        differing += sum(orders[x] != orders[y] for x in "ABC" for y in "ABCX" if x < y)
    assert differing >= 6 * 3  # a deterministic check on the committed data, not a statistic


@pytest.mark.parametrize("phase", ["pilot_a", "pilot_b"])
def test_no_chunk_guide_names_a_card_of_its_own_chunk(phase: str) -> None:
    man = _manifest(phase)
    checked = 0
    for c in man["chargen"]:
        guide = (PHASE_DIR[phase] / f"v4_guide_{phase}_{c['k']}.md").read_text("utf-8")
        names = [man["karten"][o]["card"] for o in c["karten"]]
        assert gd.whole_word_hits(guide, names) == [], c["k"]
        checked += 1
    assert checked == 6


def test_a_chunk_guide_is_the_guide_without_exactly_the_anchors_of_its_chunk() -> None:
    man = _manifest("pilot_a")
    kit = bi.load_guide_kit(ROOT)
    assert len(man["chargen"]) == 6
    for c in man["chargen"]:
        own = sorted(man["karten"][o]["card"] for o in c["karten"] if man["karten"][o]["anker"])
        assert len(own) >= 3
        guide = (PHASE_DIR["pilot_a"] / f"v4_guide_pilot_a_{c['k']}.md").read_text("utf-8")
        assert guide == kit.render(tuple(own), ())


def test_the_input_files_hold_the_chunk_cards_in_the_rater_order() -> None:
    for phase in ("pilot_a", "pilot_b"):
        man = _manifest(phase)
        assert len(man["chargen"]) == 6
        for c in man["chargen"]:
            assert set(c["eingabe"]) == set(c["reihenfolge"])
            for r, name in c["eingabe"].items():
                rows = [
                    json.loads(x)
                    for x in (PHASE_DIR[phase] / name).read_text("utf-8").splitlines()
                    if x.strip()
                ]
                assert [x["oracle_id"] for x in rows] == c["reihenfolge"][r], (phase, c["k"], r)
                assert [x["seq"] for x in rows] == list(range(1, 20))
                assert all(set(x) == {"seq", "oracle_id", "card", "card_block"} for x in rows)


# ---------------------------------------------------------------- rebuild from the card pool


@pytest.mark.parametrize("phase", ["pilot_a", "pilot_b"])
def test_the_inputs_rebuild_byte_identical_from_the_draw(phase: str, tmp_path: Path) -> None:
    try:
        cards = bi.load_card_data(ROOT)
    except ModuleNotFoundError as exc:  # no src on the path or a missing library
        pytest.skip(f"NOT RUN (not a pass): the card pool cannot be built here: {exc}")
    out = tmp_path / "inputs"
    argv = [
        "build", "--phase", phase, "--draw", str(DRAW), "--repo", str(ROOT),
        "--inputs-out", str(out), "--rater-root", str(tmp_path / "raters"),
        "--analyst-out", str(tmp_path / "analyst"),
        "--struck", str(V4 / "anchor_strikes_v4.json"),
    ]  # fmt: skip
    if phase == "pilot_a":
        argv.append("--with-x")
    assert bi.main(argv, card_data=cards) == 0
    built = {p.name: p.read_bytes() for p in out.iterdir()}
    committed = {p.name: p.read_bytes() for p in PHASE_DIR[phase].iterdir()}
    assert built == committed
    assert (
        hashlib.sha256(built[f"v4_manifest_{phase}.json"]).hexdigest()
        == (ev.PINNED_MANIFEST_SHA256[phase])
    )
