"""Research-only ledger consistency checks (Refs #2248 #2254)."""

import pytest
from scripts.analysis.plan_ledger_audit_2248 import audit


def row(**changes):
    return (
        dict(
            source="chulane_archidekt",
            bracket="B4",
            source_id="demo",
            content_hash="a" * 16,
            decision="bestätigt",
            evidence_summary="lf=6, rmp=9, drw=19, cr=24",
            rationale="review (lf=6, rmp=9, drw=19, cr=24)",
        )
        | changes
    )


def check(*rows):
    return audit({"schema_version": 1, "decisions": list(rows)})


def test_matching_counts_do_not_certify_primary_plan():
    assert check(row()) == {"rows": 1, "marked_confirmed": 1, "findings": []}


@pytest.mark.parametrize(
    "changes",
    [
        {"rationale": "lf=6, rmp=9, drw=19, cr=25"},
        {"rationale": "cr=24, cr=27"},
        {"rationale": "lf=0, rmp=9, drw=19, cr=24"},
        {"rationale": "cr=24.5"},
        {"rationale": " "},
        {"evidence_summary": None},
        {"evidence_summary": 123},
        {"source_id": ""},
        {"content_hash": "bad"},
        {"decision": "unknown"},
    ],
)
def test_bad_row_is_reported_without_echoing_input(changes):
    findings = check(row(**changes))["findings"]
    assert len(findings) == 1
    assert findings[0]["row"] == 1
    assert "demo" not in str(findings)


def test_missing_is_not_zero_and_exclusions_are_checked_too():
    result = check(
        row(evidence_summary="cr=0", rationale="no primary evidence", decision="unklar"),
        row(source_id="other", decision="ausgeschlossen", rationale="cr=1"),
    )
    assert result["marked_confirmed"] == 0
    assert result["findings"] == [{"row": 2, "problems": ["conflict:cr"]}]


def test_duplicate_identity_with_hash_drift_and_distinct_source():
    result = check(row(), row(content_hash="b" * 16), row(source="chulane_edhrec_corpus"))
    assert result["findings"] == [{"row": 2, "problems": ["duplicate_identity"]}]


@pytest.mark.parametrize(
    "payload",
    [{}, {"schema_version": 1, "decisions": []}, {"schema_version": 2, "decisions": [row()]}],
)
def test_invalid_or_empty_input(payload):
    with pytest.raises(ValueError):
        audit(payload)


def test_cli_conflict_and_invalid_input(monkeypatch, capsys):
    import io
    import json

    from scripts.analysis.plan_ledger_audit_2248 import main

    data = {"schema_version": 1, "decisions": [row(rationale="cr=25")]}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(data)))
    assert main() == 1
    assert json.loads(capsys.readouterr().out)["findings"] == [
        {"row": 1, "problems": ["conflict:cr"]}
    ]
    monkeypatch.setattr("sys.stdin", io.StringIO("invalid"))
    assert main() == 2
    assert "Invalid ledger input" in capsys.readouterr().err


@pytest.mark.parametrize("blank", ["cr=", "cr=)", "cr=,drw=19", "cr=   "])
def test_explicit_blank_count_is_invalid(blank):
    assert check(row(rationale=blank))["findings"] == [{"row": 1, "problems": ["invalid:cr"]}]


@pytest.mark.parametrize("field", ["schema_version", "decisions", "rationale"])
def test_duplicate_json_key_at_any_level_is_rejected(monkeypatch, capsys, field):
    import io
    import json

    from scripts.analysis.plan_ledger_audit_2248 import main

    data = json.dumps({"schema_version": 1, "decisions": [row()]})
    key = json.dumps(field) + ":"
    data = data.replace(key, key + '"cr=25",' + key, 1)
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert main() == 2
    assert capsys.readouterr().out == ""
