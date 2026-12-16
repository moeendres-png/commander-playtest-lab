"""Release inventory regressions for the fixed 2026-12-16 snapshot."""

import json

import pytest
from scripts.analysis import rating_release_matrix_2108 as audit


def test_separate_contexts_and_prior_exposures(capsys):
    assert audit.main() != 0
    data = json.loads(capsys.readouterr().out)
    assert data["decision"] == "STOP"
    assert data["distinct_oracle_ids"] == 6687
    rows = data["contexts"]
    assert len(rows) == 18
    keyed = {(r["deck"], r["seats"], r["bracket"]): r for r in rows}
    assert len(keyed) == len(rows)
    for (deck, seats, bracket), row in keyed.items():
        assert bracket in (3, 4, 5)
        assert row["qualified_count"] is None
        if (seats, bracket) != (6, 3):
            assert row["working"] is None
        else:
            assert (
                row["working"]
                == {
                    "tam": dict(slots=1649, numeric=1649, reviewed=692, single=957, hold=0),
                    "chulane": dict(slots=5660, numeric=5659, reviewed=620, single=5039, hold=1),
                }[deck]
            )
    c3, c4 = data["panels"]["C3"], data["panels"]["C4"]
    assert (c3["joint"], c4["joint"]) == (12, 11)
    assert c3["public_overlap"] == []
    assert c4["public_overlap"] == ["Blooming Marsh"]
    assert [c3["reported_prior"], c4["reported_prior"]] == [1, 2]
    assert all(not x["fresh"] for x in (c3, c4))


def test_identity_conflict_is_not_clean():
    candidate = {"abc": {"panel": "C4", "name": "First"}}
    for oid, name in (("abc", "Other"), ("def", "FIRST")):
        with pytest.raises(ValueError):
            audit.overlaps(candidate, [{"oracle_id": oid, "card_name": name}])


def test_tampered_or_missing_input_stops(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(audit, "RESEARCH", tmp_path)
    for write in (False, True):
        if write:
            folder = tmp_path / audit.PRIOR
            folder.mkdir()
            (folder / "direct_mana_lands_batch_1a.json").write_text("{}")
        assert audit.main() == 2
        assert json.loads(capsys.readouterr().out) == {"decision": "STOP", "data": "UNVERIFIED"}
