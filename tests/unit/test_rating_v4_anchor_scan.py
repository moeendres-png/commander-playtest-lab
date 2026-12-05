"""The one-time anchor defect scan (``scripts/analysis/rating_v4_anchor_scan.py``): the folder it
builds, the mechanical checks of an instance's output and the strike rule. Synthetic anchors and
card blocks only; no instance runs here."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

import rating_v4_anchor_scan as sc  # noqa: E402
import rating_v4_inputs as bi  # noqa: E402

GUIDE = "# Guide\nN counts costs only; a card without a cost has N 0.\nE is the efficiency of the card.\n"
IDS = [f"{n:08d}-0000-0000-0000-000000000000" for n in (5, 2, 9, 1, 7)]
NAMES = ["Alpha", "Bravo", "Charlie", "Delta", "Echo"]


def _anchors() -> dict:
    rows = {}
    for i, (oid, name) in enumerate(zip(IDS, NAMES, strict=True)):
        rows[name] = {
            "kind": "land" if name == "Echo" else "spell",
            "oracle_id": oid,
            "rows": {"E": 50, "N": 25} if i % 2 == 0 else {"F": 60},
        }
    return {"rows": rows}


def _blocks() -> dict[str, str]:
    return {
        oid: f"Name: {name}\nOracle: When this enters, draw a card.\n   Extra   spacing here."
        for oid, name in zip(IDS, NAMES, strict=True)
    }


def _records() -> list[dict]:
    return sc.scan_input_lines(_anchors(), _blocks())


def _line(oid: str, **kw: object) -> str:
    return json.dumps({"oracle_id": oid, **kw})


def _defect(**kw: object) -> dict:
    base = {
        "criterion": "N",
        "value": 25,
        "card_quote": "When this enters, draw a card.",
        "guide_quote": "a card without a cost has N 0",
        "contradiction": "The card has no cost, so N 0 follows.",
    }
    return base | kw


def _ok_for_all(skip: frozenset[str] | set[str] = frozenset()) -> list[str]:
    return [_line(o, verdict="ok") for o in sorted(IDS) if o not in skip]


# ---------------------------------------------------------------- input records


def test_input_records_are_in_oracle_id_order_with_values_and_blocks() -> None:
    recs = _records()
    assert [r["oracle_id"] for r in recs] == sorted(IDS)
    assert [r["seq"] for r in recs] == [1, 2, 3, 4, 5]
    alpha = next(r for r in recs if r["card"] == "Alpha")
    assert alpha["rows"] == {"E": 50, "N": 25} and alpha["kind"] == "spell"
    assert alpha["card_block"].startswith("Name: Alpha")
    assert next(r for r in recs if r["card"] == "Echo")["kind"] == "land"


def test_input_records_refuse_a_card_without_block_and_an_empty_set() -> None:
    blocks = _blocks()
    del blocks[IDS[0]]
    with pytest.raises(ValueError, match="no card block"):
        sc.scan_input_lines(_anchors(), blocks)
    with pytest.raises(ValueError, match="empty"):
        sc.scan_input_lines({"rows": {}}, {})


# ---------------------------------------------------------------- evaluate


def test_all_ok_flags_nothing_and_strikes_nothing() -> None:
    res = sc.evaluate(_records(), GUIDE, "\n".join(_ok_for_all()) + "\n")
    assert res["n_ok"] == 5 and res["flagged"] == [] and res["struck"] == []
    assert res["unscanned"] == [] and res["bad_lines"] == []


def test_a_verified_defect_flags_the_card_and_whitespace_runs_count_as_one_space() -> None:
    records = _records()
    target = next(r for r in records if r["card"] == "Alpha")
    lines = _ok_for_all({target["oracle_id"]})
    lines.append(
        _line(
            target["oracle_id"],
            verdict="defect",
            defects=[_defect(card_quote="draw a card.\nExtra spacing here.")],
        )
    )
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    assert [f["card"] for f in res["flagged"]] == ["Alpha"]
    assert res["struck"] == ["Alpha"] and res["rejected_defects"] == []


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        ({"card_quote": "text that the card does not have"}, "card_quote is not literal"),
        ({"guide_quote": "a made-up sentence of the guide"}, "guide_quote is not literal"),
        ({"card_quote": "draw a card"}, "shorter than 12"),
        ({"value": 50}, "is no row of this card"),
        ({"criterion": "F"}, "is no row of this card"),
        ({"contradiction": ""}, "contradiction text missing"),
        ({"contradiction": "x" * 251}, "contradiction text missing"),
        ({"value": True}, "is no row of this card"),
        ({"value": 25.0}, "is no row of this card"),
        ({"criterion": ["N"]}, "is no row of this card"),
    ],
)
def test_a_defect_that_fails_a_check_is_void_and_the_card_is_not_flagged(
    patch: dict, reason: str
) -> None:
    records = _records()
    target = next(r for r in records if r["card"] == "Alpha")
    lines = _ok_for_all({target["oracle_id"]})
    lines.append(_line(target["oracle_id"], verdict="defect", defects=[_defect(**patch)]))
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    assert res["flagged"] == [] and res["struck"] == []
    assert len(res["rejected_defects"]) == 1 and reason in res["rejected_defects"][0]["reason"]


def test_one_good_defect_flags_the_card_even_if_another_of_it_is_void() -> None:
    records = _records()
    target = next(r for r in records if r["card"] == "Alpha")
    lines = _ok_for_all({target["oracle_id"]})
    lines.append(
        _line(
            target["oracle_id"],
            verdict="defect",
            defects=[_defect(), _defect(card_quote="no such text in the card block")],
        )
    )
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    assert [f["card"] for f in res["flagged"]] == ["Alpha"]
    assert len(res["flagged"][0]["defects"]) == 1 and len(res["rejected_defects"]) == 1


def test_at_most_three_are_struck_in_oracle_id_order_and_the_rest_are_reported() -> None:
    records = _records()
    flagged_ids = sorted(IDS)[:4]  # four valid flags; only criterion rows of that card are allowed
    lines = _ok_for_all(set(flagged_ids))
    for oid in flagged_ids:
        rec = next(r for r in records if r["oracle_id"] == oid)
        crit, val = next(iter(rec["rows"].items()))
        lines.append(_line(oid, verdict="defect", defects=[_defect(criterion=crit, value=val)]))
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    by_id = {r["oracle_id"]: r["card"] for r in records}
    want = [by_id[o] for o in flagged_ids]
    assert [f["card"] for f in res["flagged"]] == want
    assert res["struck"] == want[:3] and res["reported_not_struck"] == want[3:]
    assert sc.ev.MAX_STRUCK_ANCHORS == 3


def test_missing_duplicate_and_malformed_lines_leave_a_card_unscanned_without_a_retry() -> None:
    records = _records()
    ids = sorted(IDS)
    by_id = {r["oracle_id"]: r["card"] for r in records}
    lines = [
        _line(ids[0], verdict="ok"),
        _line(ids[1], verdict="ok"),
        _line(ids[1], verdict="ok"),  # twice: neither counts
        _line(ids[2], verdict="defect"),  # defect without defects
        _line(ids[3], verdict="maybe"),
        "not json",
        _line("99999999-0000-0000-0000-000000000000", verdict="ok"),
        "",
    ]
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    assert res["n_ok"] == 1
    assert res["unscanned"] == sorted(by_id[o] for o in ids[1:])
    assert res["flagged"] == [] and len(res["bad_lines"]) >= 5


def test_an_ok_line_with_defects_is_not_accepted() -> None:
    records = _records()
    first = sorted(IDS)[0]
    lines = [*_ok_for_all({first}), _line(first, verdict="ok", defects=[_defect()])]
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    assert res["n_ok"] == 4 and res["unscanned"] != []


def test_the_strikes_file_carries_what_the_guide_and_inputs_builders_read() -> None:
    records = _records()
    res = sc.evaluate(records, GUIDE, "\n".join(_ok_for_all()) + "\n")
    doc = json.loads(sc.strikes_file(res, {"guide": "ab", "output": "cd", "scan_input": "ef"}))
    assert doc["schema"] == sc.SCHEMA_STRIKES and doc["struck"] == []
    assert doc["sha256"] == {"guide": "ab", "output": "cd", "scan_input": "ef"}


def test_the_strikes_file_is_read_by_the_inputs_builder(tmp_path: Path) -> None:
    records = _records()
    target = sorted(IDS)[0]
    rec = next(r for r in records if r["oracle_id"] == target)
    crit, val = next(iter(rec["rows"].items()))
    lines = [
        *_ok_for_all({target}),
        _line(target, verdict="defect", defects=[_defect(criterion=crit, value=val)]),
    ]
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    path = tmp_path / "anchor_strikes_v4.json"
    path.write_text(sc.strikes_file(res, {"guide": "x"}), encoding="utf-8")
    assert bi.read_struck(path) == [rec["card"]]


# ---------------------------------------------------------------- build


class Tokens:
    def __init__(self) -> None:
        self.n = 0

    def __call__(self, nbytes: int) -> str:
        self.n += 1
        return f"{self.n:0{nbytes * 2}x}"


def _build(tmp: Path, **kw: object) -> dict:
    template = tmp / "template.md"
    template.write_text("Folder <SCAN_DIR>, <C> cards.\n", encoding="utf-8")
    seen: list[tuple] = []

    def render(exclude: tuple = (), struck: tuple = ()) -> str:
        seen.append((exclude, struck))
        return GUIDE

    out = sc.build(
        repo=tmp,
        scan_root=tmp / "scan",
        cards=bi.CardData(facts={}, blocks=_blocks()),
        guide_renderer=render,
        anchors=_anchors(),
        instructions=template,
        token_hex=Tokens(),
        **kw,
    )
    assert seen == [((), ())]  # the whole anchor set, nothing struck
    return out


def test_build_writes_the_three_files_in_a_token_folder(tmp_path: Path) -> None:
    out = _build(tmp_path)
    folder = Path(out["folder"])
    assert folder.parent == (tmp_path / "scan").resolve() and folder.name == "0000000000000001"
    assert {p.name for p in folder.iterdir()} == {
        sc.SCAN_GUIDE,
        sc.SCAN_INSTRUCTIONS,
        sc.SCAN_INPUT,
    }
    assert (folder / sc.SCAN_INSTRUCTIONS).read_text("utf-8") == f"Folder {folder}, 5 cards.\n"
    assert (folder / sc.SCAN_GUIDE).read_text("utf-8") == GUIDE
    lines = (folder / sc.SCAN_INPUT).read_text("utf-8").splitlines()
    assert [json.loads(x)["oracle_id"] for x in lines] == sorted(IDS)
    assert out["start_prompt"] == f"Read {folder}/scan_instructions.md and follow it."
    assert set(out["sha256"]) == {sc.SCAN_GUIDE, sc.SCAN_INSTRUCTIONS, sc.SCAN_INPUT}
    assert out["n_cards"] == 5


def test_build_is_refused_once_a_strike_file_exists(tmp_path: Path) -> None:
    v4 = tmp_path / sc.V4_REL
    v4.mkdir(parents=True)
    (v4 / "anchor_strikes_v4.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="runs once"):
        _build(tmp_path)


def test_build_refuses_a_template_without_the_folder_placeholder(tmp_path: Path) -> None:
    template = tmp_path / "t.md"
    template.write_text("no placeholder\n", encoding="utf-8")
    with pytest.raises(ValueError, match="placeholder"):
        sc.build(
            repo=tmp_path,
            scan_root=tmp_path / "scan",
            cards=bi.CardData(facts={}, blocks=_blocks()),
            guide_renderer=lambda *a, **k: GUIDE,
            anchors=_anchors(),
            instructions=template,
        )


def test_cli_evaluate_writes_the_strikes_file(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    records = _records()
    scan_input = tmp_path / "scan_input.jsonl"
    scan_input.write_text(sc._lines_text(records), encoding="utf-8")
    guide = tmp_path / "GUIDE_v4.md"
    guide.write_text(GUIDE, encoding="utf-8")
    output = tmp_path / "scan_output.jsonl"
    output.write_text("\n".join(_ok_for_all()) + "\n", encoding="utf-8")
    out = tmp_path / "strikes.json"
    code = sc.main(
        [
            "evaluate",
            "--scan-input", str(scan_input),
            "--guide", str(guide),
            "--output", str(output),
            "--strikes-out", str(out),
        ]
    )  # fmt: skip
    assert code == 0
    doc = json.loads(out.read_text("utf-8"))
    assert doc["struck"] == [] and doc["n_ok"] == 5 and len(doc["sha256"]) == 3
    assert "cards 5, ok 5, flagged 0" in capsys.readouterr().out


def test_the_real_template_has_the_placeholders_and_names_the_checks() -> None:
    text = (ROOT / sc.INSTRUCTIONS_REL).read_text(encoding="utf-8")
    assert "<SCAN_DIR>" in text and "<C>" in text
    assert "at least 12 characters" in text and str(sc.MIN_QUOTE) in text
    assert "Use only the Read and Write tools" in text
    assert "A difference of taste is **not** a defect" in text


# ---------------------------------------------------------------- the committed scan record

SCAN_DIR = ROOT / sc.V4_REL / "anchor_scan_v4"


def _committed() -> tuple[list[dict], str, str, dict]:
    records = [
        json.loads(x)
        for x in (SCAN_DIR / "scan_input_v4.jsonl").read_text("utf-8").splitlines()
        if x.strip()
    ]
    guide = (SCAN_DIR / "scan_guide_v4.md").read_text("utf-8")
    output = (SCAN_DIR / "scan_output_v4.jsonl").read_text("utf-8")
    strikes = json.loads((ROOT / sc.V4_REL / "anchor_strikes_v4.json").read_text("utf-8"))
    return records, guide, output, strikes


def test_the_committed_scan_record_reproduces_its_strike_file() -> None:
    records, guide, output, strikes = _committed()
    anchors = json.loads((ROOT / bi.ANCHORS_REL).read_text("utf-8"))
    assert len(records) == len(anchors["rows"]) == 61
    assert [r["oracle_id"] for r in records] == sorted(r["oracle_id"] for r in records)
    assert {r["card"] for r in records} == set(anchors["rows"])
    assert all(r["rows"] == anchors["rows"][r["card"]]["rows"] for r in records)
    result = sc.evaluate(records, guide, output)
    hashes = {
        "scan_input": sc.sha256_bytes((SCAN_DIR / "scan_input_v4.jsonl").read_bytes()),
        "guide": sc.sha256_bytes((SCAN_DIR / "scan_guide_v4.md").read_bytes()),
        "output": sc.sha256_bytes((SCAN_DIR / "scan_output_v4.jsonl").read_bytes()),
    }
    assert json.loads(sc.strikes_file(result, hashes)) == strikes
    assert strikes["schema"] == sc.SCHEMA_STRIKES and len(strikes["struck"]) <= 3
    assert strikes["unscanned"] == [] and strikes["bad_lines"] == []


def test_the_committed_strikes_are_the_ones_the_guide_and_the_inputs_builder_use() -> None:
    _, _, _, strikes = _committed()
    path = ROOT / sc.V4_REL / "anchor_strikes_v4.json"
    assert bi.read_struck(path) == strikes["struck"]
    kit = bi.load_guide_kit(ROOT)
    assert kit.render((), None) == kit.render((), tuple(strikes["struck"]))  # file is read
    start = (SCAN_DIR / "scan_start_prompt_v4.txt").read_text("utf-8").strip()
    assert start == sc.START_PROMPT


def test_a_line_with_an_unhashable_or_non_object_shape_is_a_bad_line_not_a_crash() -> None:
    records = _records()
    lines = [
        json.dumps({"oracle_id": ["x"], "verdict": "ok"}),
        json.dumps(["not", "an", "object"]),
        json.dumps({"oracle_id": 5, "verdict": "ok"}),
    ]
    res = sc.evaluate(records, GUIDE, "\n".join(lines) + "\n")
    assert len(res["bad_lines"]) == 3 and res["n_ok"] == 0 and len(res["unscanned"]) == 5


def test_the_scanned_guide_is_still_the_guide_without_a_strike() -> None:
    """The guide is fixed before the scan (Nachtrag 1 Nr 5). A later guide change belongs to a
    committed Nachtrag and must update the scan record on purpose."""
    kit = bi.load_guide_kit(ROOT)
    assert (SCAN_DIR / "scan_guide_v4.md").read_text("utf-8") == kit.render((), ())
