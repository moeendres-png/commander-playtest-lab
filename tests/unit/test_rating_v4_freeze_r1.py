"""The frozen adjustment round 1 of the v4 pilot (Freeze PR, Refs #2108, Nachtrag 2 sections 3 to 5): the
fresh seeded draw without the cards of the first pilot, the two manifests of the round and their pins.
Reads only committed files; the rebuild test needs the card pool and reports NOT RUN (never a pass) where
the pool cannot be built."""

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
import rating_v4_round_eval as rw  # noqa: E402

V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
PILOT = V4 / "pilot"
R1 = PILOT / "r1"
DRAW_R0 = PILOT / "pilot_draw_v4.json"
DRAW = R1 / "pilot_draw_v4_r1.json"
# Merge commit of the Nachtrag 2 PR (#2117), the last PR that changed the guide, the selection script or the
# round tooling. Seed = int(sha[:8], 16) (Nachtrag 2 section 3).
SEED_SOURCE_SHA = "0755a52bb6cf057530d8d5d96a328f689a55c0f7"
SEED = 123053355
EVALUATOR_SHA256 = "5e102c532bf604f874d10673fb213267b9770da5d18f377064153d2a1db363a3"
PHASE_DIR = {"pilot_a": R1 / "pilot_a_inputs", "pilot_b": R1 / "pilot_b_inputs"}


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sp = _load("select_pilot_v4_freeze_r1", V4 / "scripts/select_pilot_v4.py")
gd = _load("build_guide_v4_freeze_r1", V4 / "scripts/build_guide_v4.py")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest(phase: str) -> dict:
    return json.loads((PHASE_DIR[phase] / f"v4_manifest_{phase}.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def draw() -> dict:
    return json.loads(DRAW.read_text("utf-8"))


@pytest.fixture(scope="module")
def draw_r0() -> dict:
    return json.loads(DRAW_R0.read_text("utf-8"))


# ---------------------------------------------------------------- the draw


def test_the_seed_is_the_first_eight_hex_digits_of_the_nachtrag_2_merge_commit(draw: dict) -> None:
    assert len(SEED_SOURCE_SHA) == 40
    assert sp.seed_from_sha(SEED_SOURCE_SHA) == SEED == draw["seed"]
    assert draw["schema"] == sp.SCHEMA_DRAW
    assert json.loads(DRAW_R0.read_text("utf-8"))["seed"] != SEED


def test_the_committed_draw_is_what_the_selection_script_gives_for_that_seed(
    draw: dict, draw_r0: dict
) -> None:
    classes = json.loads((V4 / "pilot_classes_v4.json").read_text("utf-8"))
    excluded = {str(c["oracle_id"]) for c in draw_r0["cards"]}
    assert len(excluded) == 90
    assert sp.draw(classes, SEED, excluded) == draw
    assert len(draw["cards"]) == 90
    assert draw["ausgeschlossen_n"] == 90
    assert Counter(c["stratum"] for c in draw["cards"]) == {
        "kaum_fair": 6, "FM1": 8, "FM3": 4, "zwillinge": 4, "laender": 10,
        "spitze": 8, "grenz": 14, "kontrolle": 20, "schwer": 16,
    }  # fmt: skip
    assert "FM2" not in {
        c["stratum"] for c in draw["cards"]
    }  # the class is used up in the first pilot
    assert draw["aufgefuellt_aus_schwer"] == 8  # the six FM2 and the two missing twin places


def test_the_draw_shares_no_card_with_the_first_pilot_and_no_card_is_an_anchor(
    draw: dict, draw_r0: dict
) -> None:
    ids = {c["oracle_id"] for c in draw["cards"]}
    assert len(ids) == 90
    assert not ids & {c["oracle_id"] for c in draw_r0["cards"]}
    anchors = json.loads((V4 / "anchors_v4.json").read_text("utf-8"))
    anchor_ids = {a["oracle_id"] for a in anchors["rows"].values()}
    assert len(anchor_ids) == 61
    assert not anchor_ids & ids


# ---------------------------------------------------------------- manifests and pins


def test_the_round_pins_are_the_hashes_of_the_committed_manifests() -> None:
    pins = rw.ROUND_PINNED_MANIFEST_SHA256["r1"]
    assert set(pins) == {"pilot_a", "pilot_b"}
    for phase, folder in PHASE_DIR.items():
        assert _sha(folder / f"v4_manifest_{phase}.json") == pins[phase], phase
    assert not set(pins.values()) & set(ev.PINNED_MANIFEST_SHA256.values())
    assert rw.ROUND_PINNED_MANIFEST_SHA256["r2"] == {}  # round 2 is not frozen


def test_the_first_pilot_pins_and_the_evaluator_are_unchanged() -> None:
    assert set(ev.PINNED_MANIFEST_SHA256) == {"pilot_a", "pilot_b"}
    assert ev.PINNED_MANIFEST_SHA256["pilot_a"].startswith("703d3fc4ed77ea81")
    assert ev.PINNED_MANIFEST_SHA256["pilot_b"].startswith("cc8bf46f43e6506c")
    assert _sha(ROOT / "scripts/analysis/rating_v4_eval.py") == EVALUATOR_SHA256


@pytest.mark.parametrize("phase", ["pilot_a", "pilot_b"])
def test_the_manifests_declare_round_r1_and_the_wrapper_accepts_them(phase: str) -> None:
    man = _manifest(phase)
    assert man["runde"] == "r1" and man["phase"] == phase
    assert rw.manifest_round(PHASE_DIR[phase] / f"v4_manifest_{phase}.json") == "r1"
    # no FM2 card in the round: the wrapper says so (the gate cannot)
    assert rw.fm2_note(PHASE_DIR[phase] / f"v4_manifest_{phase}.json") is not None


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
def test_the_folder_holds_the_round_guide_and_the_unchanged_schema(phase: str) -> None:
    folder = PHASE_DIR[phase]
    assert _sha(folder / "GUIDE_v4.md") == _sha(V4 / "GUIDE_v4_r1.md")
    assert _sha(folder / "GUIDE_v4.md") != _sha(V4 / "GUIDE_v4.md")
    assert _sha(folder / "output_schema_v4.json") == _sha(V4 / "output_schema_v4.json")
    assert (folder / "v4_rater_instructions.md").read_bytes() == (
        PILOT / "pilot_a_inputs" / "v4_rater_instructions.md"
    ).read_bytes()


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
    strata = Counter(v["schicht"] for o, v in man["karten"].items() if o not in anchors)
    assert strata["FM2"] == 0 and strata["zwillinge"] == 4


def test_the_anchors_are_the_same_ten_as_in_the_first_pilot() -> None:
    first = json.loads((PILOT / "pilot_a_inputs/v4_manifest_pilot_a.json").read_text("utf-8"))
    ids_first = {o for o, v in first["karten"].items() if v["anker"]}
    for phase in PHASE_DIR:
        ids = {o for o, v in _manifest(phase)["karten"].items() if v["anker"]}
        assert (
            ids == ids_first
        )  # anchors are not struck or redrawn in a round (Nachtrag 2 section 2)


def test_only_pilot_a_has_rater_x_and_pilot_b_has_another_composition() -> None:
    a, b = _manifest("pilot_a"), _manifest("pilot_b")
    assert all(set(c["reihenfolge"]) == {"A", "B", "C", "X"} for c in a["chargen"])
    assert all(set(c["reihenfolge"]) == {"A", "B", "C"} for c in b["chargen"])
    assert {o for o, v in a["karten"].items() if not v["anker"]} == {
        o for o, v in b["karten"].items() if not v["anker"]
    }
    chunks_a = sorted(sorted(c["karten"]) for c in a["chargen"])
    chunks_b = sorted(sorted(c["karten"]) for c in b["chargen"])
    assert chunks_a != chunks_b
    twins: dict[str, list[str]] = {}
    for o, v in a["karten"].items():
        if v.get("paar"):
            twins.setdefault(v["paar"], []).append(o)
    assert len(twins) == 2 and all(len(p) == 2 for p in twins.values())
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


@pytest.mark.parametrize("phase", ["pilot_a", "pilot_b"])
def test_a_chunk_guide_is_the_round_guide_without_exactly_the_anchors_of_its_chunk(
    phase: str,
) -> None:
    man = _manifest(phase)
    kit = bi.load_guide_kit(ROOT, "r1")
    assert len(man["chargen"]) == 6
    for c in man["chargen"]:
        own = sorted(man["karten"][o]["card"] for o in c["karten"] if man["karten"][o]["anker"])
        assert len(own) >= 3
        guide = (PHASE_DIR[phase] / f"v4_guide_{phase}_{c['k']}.md").read_text("utf-8")
        assert guide == kit.render(tuple(own), ())


@pytest.mark.parametrize("phase", ["pilot_a", "pilot_b"])
def test_the_input_files_hold_the_chunk_cards_in_the_rater_order(phase: str) -> None:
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
        "build", "--phase", phase, "--round", "r1", "--draw", str(DRAW), "--repo", str(ROOT),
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
        == (rw.ROUND_PINNED_MANIFEST_SHA256["r1"][phase])
    )
