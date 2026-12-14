"""Synthetic audit records only; no source or rating admission."""

import json

import pytest
from scripts.analysis import usage_gaps_2248_2254 as gaps


def record(**change):
    return {
        "quelle": "edhrec",
        "commander": gaps.TAM_NAME,
        "decktyp": gaps.DECKTYPES[gaps.TAM_NAME],
        "bracket": "B4",
        "oracle_id": "synthetic",
        "metrik": "edhrec_inclusion",
        "einheit": "decks",
        "status": "belegt",
        "n": 0,
        "N": 20,
        "filter": {"commander": gaps.TAM_NAME, "bracket": "B4", "decktyp_gefiltert": False},
    } | change


@pytest.mark.parametrize(
    "change",
    [
        {"n": True},
        {"n": 0.0},
        {"n": -1},
        {"n": 21},
        {"n": None},
        {"N": True},
        {"N": 20.0},
        {"N": 0},
        {"N": -1},
        {"N": 19},
        {"status": "fehlt", "N": None},
        {"status": "gesperrt", "n": None},
        {"status": "other"},
        {"einheit": "lift_ratio"},
        {"metrik": "unknown"},
        {"quelle": "archidekt"},
        {"bracket": "B3"},
        {"decktyp": "other"},
        {"extra": [float("inf")]},
        {"extra": float("nan")},
    ],
)
def test_bad_row(change):
    with pytest.raises(ValueError):
        gaps._gap_line(record(**change), set())


def test_unfiltered_is_not_a_plan_and_duplicate_cannot_hide_behind_metadata():
    seen = set()
    row = record()
    assert gaps._observed_scope(row) == "commander_unfiltered"
    assert gaps._gap_line(row, seen) == json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
    with pytest.raises(ValueError, match="duplicate"):
        gaps._gap_line(row | {"datenstand": "later"}, seen)
    row["filter"]["decktyp_gefiltert"] = True
    with pytest.raises(ValueError):
        gaps._gap_line(row, set())


def test_ratios_are_not_deck_counts():
    row = record(metrik="edhrec_lift", einheit="lift_ratio", n=3.5, N=2, status="dünn")
    row["filter"]["alter_synergy_wert_uebernommen"] = False
    assert json.loads(gaps._gap_line(row, set())) == row
    for value in (True, -0.5, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            gaps._gap_line(row | {"n": value}, set())


def synthetic(monkeypatch, folder):
    oid = "synthetic"
    roster = [{"oracle_id": oid, "faces": ["one"]}]
    hit = {"num_decks": 0, "potential_decks": 20, "lift": 1.5}
    hashes = dict.fromkeys(gaps.BRACKET_ORDER, "fixture")
    empty = {b: [] for b in hashes}
    by_bracket = {b: {oid: hit} for b in hashes}
    monkeypatch.setattr(
        gaps,
        "_load_oracle_lookup",
        lambda _: ({}, {gaps.TAM_NAME: "tam"}, {gaps.CHULANE_NAME: "chu"}),
    )
    monkeypatch.setattr(gaps, "_load_candidate_rosters", lambda: (roster, roster))
    monkeypatch.setattr(gaps, "load_verified_archidekt_tam", lambda *_: (empty, {}, "fixture"))
    monkeypatch.setattr(gaps, "load_verified_archidekt_chulane", lambda *_: (empty, {}, hashes))
    for name in ("load_edhrec_tam", "load_edhrec_chulane"):
        monkeypatch.setattr(gaps, name, lambda _: (by_bracket, {}, hashes))

    def run():
        return gaps.build_gaps_and_summaries(
            folder / "unused", folder / "gaps", folder / "summary", folder / "pairs"
        )

    return run, roster, hit


def test_output_boundary(monkeypatch, tmp_path):
    run, roster, hit = synthetic(monkeypatch, tmp_path)
    assert run()["gaps_jsonl_lines"] == 42
    outputs = [tmp_path / p for p in ("gaps", "summary", "pairs")]
    before = [p.read_bytes() for p in outputs]
    rows = [json.loads(line) for line in before[0].splitlines()]
    assert {gaps._observed_scope(row) for row in rows} == {
        "unavailable",
        "commander_unfiltered",
        "heuristic_unverified",
    }
    assert all(
        row["n"] is None and row["N"] is None
        for row in rows
        if row["status"] in {"fehlt", "gesperrt"}
    )
    hit["num_decks"] = 21
    with pytest.raises(ValueError):
        run()
    hit["num_decks"] = 0
    roster.append(roster[0])
    with pytest.raises(ValueError, match="duplicate"):
        run()
    assert [p.read_bytes() for p in outputs] == before


@pytest.mark.parametrize(
    "field,bad", [("num_decks", True), ("potential_decks", 20.0), ("lift", False)]
)
def test_numeric_json_is_not_silently_coerced(monkeypatch, tmp_path, field, bad):
    monkeypatch.setattr(gaps, "DATA_DIR", tmp_path)
    directory = tmp_path / "tam_evidence_20261211"
    directory.mkdir()
    row = {"card": "Synthetic", "num_decks": 1, "potential_decks": 20, "lift": 1.5}
    row[field] = bad
    payload = {"denominators": {"optimized_B4": 20}, "rows": [row]}
    (directory / "tam_bracket_signals_b4.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        gaps.load_edhrec_tam({"Synthetic": "synthetic"})
