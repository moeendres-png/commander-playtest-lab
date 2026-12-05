"""Adjustment rounds of the v4 pilot (Nachtrag 2, Refs #2108): the revised guide body, the draw without
the cards of earlier pilots, the round key of the manifest and the round wrapper of the evaluator.

Reads committed files and synthetic copies only. The first pilot (round r0) must stay byte-identical."""

from __future__ import annotations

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
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

FM_RANGE = re.compile(
    r"\b[EFTRKN]\b[^.|]{0,24}?(?:\d+ to \d+|at most \d+|at least \d+|at \d+ or more|about \d+)"
)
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


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


gd = _load("build_guide_v4_rounds_test", SCRIPTS / "build_guide_v4.py")
sp = _load("select_pilot_v4_rounds_test", SCRIPTS / "select_pilot_v4.py")
ev = _load("rating_v4_eval_rounds_test", ROOT / "scripts/analysis/rating_v4_eval.py")
bi = _load("rating_v4_inputs_rounds_test", ROOT / "scripts/analysis/rating_v4_inputs.py")
rw = _load("rating_v4_round_eval_rounds_test", ROOT / "scripts/analysis/rating_v4_round_eval.py")


@pytest.fixture(scope="module")
def guide0() -> str:
    return (V4 / "GUIDE_v4.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def guide1() -> str:
    return (V4 / "GUIDE_v4_r1.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def anchors() -> dict[str, Any]:
    return json.loads((V4 / "anchors_v4.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def facts() -> dict[str, dict]:
    rows = [
        json.loads(x) for x in (V3 / "facts_v2.jsonl").read_text(encoding="utf-8").splitlines() if x
    ]
    assert len(rows) == 922
    return {r["name"]: r for r in rows}


# ---------------------------------------------------------------- the revised guide


def test_the_round_guide_is_byte_identical_to_its_rendering(guide1: str) -> None:
    body, target = gd.round_paths("r1")
    assert target.name == "GUIDE_v4_r1.md" and body.name == "guide_v4_body_r1.md"
    assert gd.render_guide(body=body).encode("utf-8") == target.read_bytes()
    assert gd.render_guide(body=body) == guide1
    assert gd.main(["--round", "r1", "--check"]) == 0
    assert gd.main(["--check"]) == 0  # the first pilot's guide is untouched


def test_an_unknown_round_is_refused() -> None:
    with pytest.raises(gd.GuideError, match="round must be one of"):
        gd.round_paths("r9")


def test_only_the_new_rules_differ_and_the_tables_are_the_same(guide0: str, guide1: str) -> None:
    head0, tables0 = guide0.split("#### Spells", 1)
    head1, tables1 = guide1.split("#### Spells", 1)
    assert tables0 == tables1  # same anchors, same strike list, same values
    assert "10. **Bracket before you score.**" in head1 and "Bracket before" not in head0
    for rule in ("P1", "P2", "P3", "P4", "P5"):
        assert f"**{rule} " in head1 and f"**{rule} " not in head0, rule
    assert "| FM11 |" in head1 and "| FM11 |" not in head0
    # every line of the first guide is still there, unchanged, except the title and the failure-mode count
    gone = [ln for ln in head0.splitlines() if ln.strip() and ln not in head1.splitlines()]
    assert gone == [
        "# Card rating guide: Chulane, Teller of Tales (version 4)",
        "Ratings go wrong in these ten ways. Each line gives the rule and a card shape (a shape, not a card) with the range its criteria belong in.",
    ], gone


def test_the_new_failure_mode_row_has_mode_rule_and_a_range(guide1: str) -> None:
    for fm in range(1, 12):
        row = re.search(rf"^\| FM{fm} \|(.+)$", guide1, flags=re.MULTILINE)
        assert row is not None, f"FM{fm} missing"
        assert row.group(1).count("|") == 3, f"FM{fm}: needs mode, rule and shape cells"
        assert FM_RANGE.search(row.group(1).split("|")[2]), f"FM{fm}: needs a range"
    assert "Ratings go wrong in these eleven ways" in guide1


def test_the_failure_mode_caps_of_the_gate_still_hold(guide1: str) -> None:
    rows = {
        m.group(1): m.group(2)
        for m in re.finditer(r"^\| (FM[123]) \|(.+)$", guide1, flags=re.MULTILINE)
    }
    assert sorted(rows) == ["FM1", "FM2", "FM3"]
    for fm, caps in ev.FM_CAPS.items():
        for crit in ("F", "K"):
            found = re.findall(rf"\b{crit} (?:at most|0 to) (\d+)", rows[fm])
            assert found and max(int(v) for v in found) == caps[crit], (fm, crit, found)


def test_no_pool_card_name_in_the_round_guide_outside_the_anchor_tables(
    guide1: str, facts: dict[str, dict]
) -> None:
    head = guide1.split("## Anchors")[0]
    assert gd.whole_word_hits(head, sorted(facts)) == []
    tables = "#### Spells" + guide1.split("#### Spells", 1)[1]
    stray = gd.whole_word_hits(tables, sorted(n for n in facts if n not in _anchor_names()))
    assert stray == [], stray


def _anchor_names() -> set[str]:
    data = json.loads((V4 / "anchors_v4.json").read_text(encoding="utf-8"))
    return set(data["rows"])


def test_the_round_guide_keeps_the_blindness_rules_and_hints_no_design(guide1: str) -> None:
    low = " ".join(guide1.lower().split())
    assert "never refer to an earlier rating" in low
    assert "never use, look up or guess how often a card is played" in low
    assert HINTS.findall(guide1) == []
    scale = guide1.split("## The scale")[1].split("## The criteria")[0].lower()
    assert not any(w in scale for w in BANNED)
    new_rules = guide1.split("### P. ")[1].split("## Named failure modes")[0].lower()
    assert not any(w in new_rules for w in BANNED)


def test_the_new_rule_ranges_agree_with_the_anchor_values(
    anchors: dict[str, Any], guide1: str
) -> None:
    def value(group: str, crit: str, card: str) -> int:
        rows = [r for r in anchors[group][crit] if r["card"] == card]
        assert len(rows) == 1, (group, crit, card)
        return int(rows[0]["value"])

    # P2: a body at the median is the plain-body reference of the E table; FM4 shape holds
    assert value("spell", "E", "Grizzly Bears") == 25  # P2: "at the median, E 25"
    fm4 = re.search(r"^\| FM4 \|(.+)$", guide1, flags=re.MULTILINE)
    assert fm4 is not None and "E 25 to 50" in fm4.group(1)  # P2: "30 to 50" lies inside
    p2 = guide1.split("- **P2 Body line.**")[1].split("- **P3")[0]
    assert "at the median, E 25" in p2 and "E 30 to 50" in p2 and "E 50 to 60" in p2
    assert "never gets more than 60" in p2
    assert "no peer larger" in p2 and "next lower range" in p2
    # P3: always tapped -> N 45 to 55 for the entry alone; extra costs add up to the table's 75
    assert 45 <= value("land", "N", "Tranquil Cove") <= 55
    assert value("land", "N", "Maze's End") >= 75  # tapped + colourless + bounce cost
    assert value("land", "E", "Tranquil Cove") <= 35
    assert value("land", "E", "Selesnya Guildgate") <= 35
    # P3: untapped on a condition -> N 10 to 25, E 65 to 80, R 90 to 100
    assert 10 <= value("land", "N", "Prairie Stream") <= 25
    assert 65 <= value("land", "E", "Prairie Stream") <= 80
    assert 90 <= value("land", "R", "Prairie Stream") <= 100
    # P3: filter -> E at most 35, R at most 55
    assert (
        value("land", "E", "Sungrass Prairie") <= 35
        and value("land", "R", "Sungrass Prairie") <= 55
    )
    # P4: own-side resources T 25, an own-side boost T 30, a body without text T 0
    for card in ("Cultivate", "Elvish Mystic", "Farseek", "Llanowar Elves", "Sol Ring"):
        assert value("spell", "T", card) == 25, card
    assert value("spell", "T", "Wilt-Leaf Liege") == 30
    assert value("spell", "T", "Grizzly Bears") == 0


def test_the_new_rules_leak_only_the_anchors_named_in_the_nachtrag(anchors: dict[str, Any]) -> None:
    """The ten hidden anchors (seed 20261128) whose value a section P rule restates; the Nachtrag lists them."""
    rows = anchors["rows"]
    kinds: dict[str, set[str]] = {}
    for table in ("spell", "land"):
        for rs in anchors[table].values():
            for r in rs:
                kinds.setdefault(r["card"], set()).add(r["kind"])
    new = {n for n, k in kinds.items() if k == {"v4_consensus"}}

    def pick(names: Any) -> list[str]:
        return sorted(rows[n]["oracle_id"] for n in names)

    import random

    rng = random.Random(20261128)
    old_s = pick(n for n in rows if rows[n]["kind"] == "spell" and n not in new)
    old_l = pick(n for n in rows if rows[n]["kind"] == "land" and n not in new)
    new_s = pick(n for n in rows if rows[n]["kind"] == "spell" and n in new)
    ids = {*rng.sample(old_s, 3), *rng.sample(old_l, 2), *rng.sample(new_s, 5)}
    hidden = sorted(n for n, r in rows.items() if r["oracle_id"] in ids)
    assert len(hidden) == 10
    nachtrag = (ROOT / "docs/analysis-reports/rating_v4_plan_nachtrag2_20261205.md").read_text(
        "utf-8"
    )
    assert "Sol Ring" in hidden and "Sol Ring" in nachtrag  # T 25 of P4 restates its hidden row
    assert "Hinweis zur Verdeckung" in nachtrag


# ---------------------------------------------------------------- the draw without earlier cards


def _classes() -> dict[str, Any]:
    return json.loads((V4 / "pilot_classes_v4.json").read_text(encoding="utf-8"))


def _draw_ids(draw: dict[str, Any]) -> set[str]:
    return {c["oracle_id"] for c in draw["cards"]}


def test_a_draw_without_exclusion_is_still_the_frozen_first_draw() -> None:
    first = json.loads((V4 / "pilot/pilot_draw_v4.json").read_text(encoding="utf-8"))
    again = sp.draw(_classes(), first["seed"])
    assert sp.dumps(again) == (V4 / "pilot/pilot_draw_v4.json").read_text(encoding="utf-8")
    assert "ausgeschlossen_n" not in again


def test_a_fresh_draw_shares_no_card_with_the_excluded_draw_and_fills_from_schwer() -> None:
    first = json.loads((V4 / "pilot/pilot_draw_v4.json").read_text(encoding="utf-8"))
    used = _draw_ids(first)
    assert len(used) == 90
    fresh = sp.draw(_classes(), 4242, used)
    ids = _draw_ids(fresh)
    assert len(ids) == 90 and ids & used == set()
    sizes = {k: len(v) for k, v in fresh["strata"].items()}
    # the class FM2 has three cards, all used in the first draw; two of five twin pairs are left
    assert sizes["FM2"] == 0 and sizes["zwillinge"] == 4 and sizes["FM1"] == 8
    assert sizes["schwer"] == 8 + 6 + 2 and fresh["aufgefuellt_aus_schwer"] == 8
    assert fresh["ausgeschlossen_n"] == 90
    assert sum(sizes.values()) == 90


def test_the_fresh_draw_is_deterministic_and_depends_on_the_seed() -> None:
    first = json.loads((V4 / "pilot/pilot_draw_v4.json").read_text(encoding="utf-8"))
    used = _draw_ids(first)
    a, b, c = (
        sp.draw(_classes(), 7, used),
        sp.draw(_classes(), 7, used),
        sp.draw(_classes(), 8, used),
    )
    assert sp.dumps(a) == sp.dumps(b)
    assert sp.dumps(a) != sp.dumps(c)


def test_a_twin_pair_with_one_excluded_member_is_dropped_whole() -> None:
    classes = _classes()
    pairs = classes["classes"]["zwillinge"]
    assert len(pairs) == 5
    one = pairs[0][0]["oracle_id"]
    fresh = sp.draw(classes, 1, {one})
    twin_ids = set(fresh["strata"]["zwillinge"])
    assert one not in twin_ids and pairs[0][1]["oracle_id"] not in twin_ids
    assert len(twin_ids) == 6


def test_the_draw_cli_takes_earlier_draws_and_writes_the_fresh_one(tmp_path: Path) -> None:
    out = tmp_path / "fresh.json"
    code = sp.main(
        [
            "draw",
            "--seed",
            "99",
            "--exclude",
            str(V4 / "pilot/pilot_draw_v4.json"),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    fresh = json.loads(out.read_text(encoding="utf-8"))
    first = json.loads((V4 / "pilot/pilot_draw_v4.json").read_text(encoding="utf-8"))
    assert _draw_ids(fresh) & _draw_ids(first) == set()
    assert fresh["seed"] == 99


# ---------------------------------------------------------------- the round key of the manifest


def test_the_first_pilot_manifests_carry_no_round_key() -> None:
    for phase in ("pilot_a", "pilot_b"):
        man = json.loads(
            (V4 / "pilot" / f"{phase}_inputs" / f"v4_manifest_{phase}.json").read_text("utf-8")
        )
        assert "runde" not in man


def test_the_guide_kit_of_round_r1_renders_the_revised_body(guide1: str, guide0: str) -> None:
    kit1 = bi.load_guide_kit(ROOT, "r1")
    kit0 = bi.load_guide_kit(ROOT)
    assert kit1.render((), ()) == guide1
    assert kit0.render((), ()) == guide0
    assert kit1.render(("Counterspell",), ()) != kit0.render(("Counterspell",), ())
    assert "Counterspell" not in kit1.render(("Counterspell",), ()).split("#### Spells")[0]


def test_the_builder_cli_has_a_round_option_and_refuses_an_unknown_round() -> None:
    parser = bi.build_parser()
    ns = parser.parse_args(
        [
            "build", "--phase", "pilot_a", "--draw", "d", "--repo", ".", "--inputs-out", "i",
            "--rater-root", "r", "--analyst-out", "a", "--round", "r1",
        ]
    )  # fmt: skip
    assert ns.runde == "r1"
    with pytest.raises(SystemExit):
        parser.parse_args(
            [
                "build", "--phase", "pilot_a", "--draw", "d", "--repo", ".", "--inputs-out", "i",
                "--rater-root", "r", "--analyst-out", "a", "--round", "r9",
            ]
        )  # fmt: skip


# ---------------------------------------------------------------- the round wrapper


def _manifest(path: Path, runde: str | None) -> Path:
    man: dict[str, Any] = {"schema": ev.SCHEMA_MANIFEST, "phase": "pilot_a"}
    if runde is not None:
        man["runde"] = runde
    path.write_text(json.dumps(man), encoding="utf-8")
    return path


def _args(manifest: Path, tmp: Path) -> list[str]:
    return [
        "hits", "--manifest", str(manifest), "--inputs-dir", str(tmp), "--rater-dir", str(tmp),
        "--checksums", str(tmp / "SUMS"), "--out", str(tmp / "hits.json"),
    ]  # fmt: skip


def test_a_manifest_of_another_round_is_refused_before_the_evaluator_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    r1 = _manifest(tmp_path / "m1.json", "r1")
    r0 = _manifest(tmp_path / "m0.json", None)
    assert rw.main(["--round", "r0", *_args(r1, tmp_path)]) == 2
    assert "belongs to round r1" in capsys.readouterr().err
    assert rw.main(["--round", "r1", *_args(r0, tmp_path)]) == 2
    assert "belongs to round r0" in capsys.readouterr().err


def test_an_unpinned_round_manifest_is_refused_by_the_evaluator(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    r1 = _manifest(tmp_path / "m1.json", "r1")
    monkeypatch.setitem(rw.ROUND_PINNED_MANIFEST_SHA256, "r1", {})
    assert rw.main(["--round", "r1", *_args(r1, tmp_path)]) == 2
    assert "no pinned manifest SHA-256 for phase pilot_a" in capsys.readouterr().err


def test_a_wrong_pin_is_refused_and_the_evaluator_pins_are_restored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    r1 = _manifest(tmp_path / "m1.json", "r1")
    monkeypatch.setitem(rw.ROUND_PINNED_MANIFEST_SHA256, "r1", {"pilot_a": "0" * 64})
    before = dict(ev.PINNED_MANIFEST_SHA256)
    assert before and "pilot_a" in before
    assert rw.main(["--round", "r1", *_args(r1, tmp_path)]) == 2
    assert "!= pinned" in capsys.readouterr().err
    assert before == ev.PINNED_MANIFEST_SHA256  # the first pilot's pins are back


def test_the_right_pin_passes_the_pin_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    r1 = _manifest(tmp_path / "m1.json", "r1")
    digest = ev.sha256_file(r1)
    monkeypatch.setitem(rw.ROUND_PINNED_MANIFEST_SHA256, "r1", {"pilot_a": digest})
    assert rw.main(["--round", "r1", *_args(r1, tmp_path)]) == 2  # fails later: no cards and chunks
    err = capsys.readouterr().err
    assert "pinned" not in err and "manifest needs 'karten' and 'chargen'" in err


def test_round_pins_equal_to_a_first_pilot_pin_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    r1 = _manifest(tmp_path / "m1.json", "r1")
    first_pin = next(iter(ev.PINNED_MANIFEST_SHA256.values()))
    monkeypatch.setitem(rw.ROUND_PINNED_MANIFEST_SHA256, "r1", {"pilot_a": first_pin})
    assert rw.main(["--round", "r1", *_args(r1, tmp_path)]) == 2
    assert "are pins of the first pilot" in capsys.readouterr().err


def test_a_manifest_without_an_fm2_card_gets_a_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    man = {
        "schema": ev.SCHEMA_MANIFEST,
        "phase": "pilot_a",
        "runde": "r1",
        "karten": {"x": {"schicht": "FM1"}, "y": {"schicht": "grenz"}},
        "chargen": [{"karten": ["x", "y"]}],
    }
    path = tmp_path / "m.json"
    path.write_text(json.dumps(man), encoding="utf-8")
    note = rw.fm2_note(path)
    assert note is not None and "FM2" in note and "nicht geprueft" in note
    man["karten"]["y"]["schicht"] = "FM2"
    path.write_text(json.dumps(man), encoding="utf-8")
    assert rw.fm2_note(path) is None
    # the first pilot's manifest holds three FM2 cards: no note
    first = V4 / "pilot/pilot_a_inputs/v4_manifest_pilot_a.json"
    assert rw.fm2_note(first) is None


def test_the_round_wrapper_does_not_touch_the_evaluator_file() -> None:
    # the first pilot's result records this hash (result_pilot_a.json, skript_sha256)
    result = json.loads(
        (V4 / "pilot/pilot_a_run/auswertung/result_pilot_a.json").read_text(encoding="utf-8")
    )
    assert result["herkunft"]["skript_sha256"] == ev.sha256_file(
        ROOT / "scripts/analysis/rating_v4_eval.py"
    )


def test_the_first_pilot_reruns_through_the_wrapper_byte_identical(tmp_path: Path) -> None:
    run = V4 / "pilot/pilot_a_run"
    inputs = V4 / "pilot/pilot_a_inputs"
    names = ("result_pilot_a.json", "report_pilot_a.md", "h_v4_pilot_a.jsonl", "SHA256SUMS")
    out = {n: tmp_path / n for n in names}
    code = rw.main(
        [
            "--round", "r0", "pilot",
            "--manifest", str(inputs / "v4_manifest_pilot_a.json"),
            "--inputs-dir", str(inputs),
            "--rater-dir", str(run / "raterdir"),
            "--checksums", str(run / "SHA256SUMS_freeze"),
            "--hits", str(run / "hits_pilot_a.json"),
            "--classification", str(run / "classification_pilot_a.json"),
            "--classification-sha256",
            "9c18aae8f4d234c9f21f94e6e52c0e90eea7b32f4f8418d1ff2a09db3cebb46d",
            "--run-log", str(run / "run_log_pilot_a_public.json"),
            "--old-ratings",
            str(ROOT / "data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl"),
            "--out", str(out[names[0]]), "--report", str(out[names[1]]),
            "--h-out", str(out[names[2]]), "--sums-out", str(out[names[3]]),
        ]
    )  # fmt: skip
    assert code == 0
    for name in names:
        assert out[name].read_bytes() == (run / "auswertung" / name).read_bytes(), name
