"""CLI evidence only: simulated fingerprints, no XMage or qualification claim."""

import json
from types import SimpleNamespace

import pytest
from scripts import check_studio_series_identity as check


@pytest.mark.parametrize(
    ("updates", "expected"),
    [
        ({}, True),
        ({"winners": [2]}, False),
        ({"decisions": 2}, False),
        ({"semantic": "f" * 64}, False),
        ({"status": "failed"}, False),
    ],
)
def test_batch_identity_requires_all_three_fields(monkeypatch, tmp_path, capsys, updates, expected):
    _check_batch(monkeypatch, tmp_path, capsys, {}, updates, expected)


@pytest.mark.parametrize("field", ["winners", "decisions", "semantic"])
def test_batch_missing_both_is_not_agreement(monkeypatch, tmp_path, capsys, field):
    _check_batch(monkeypatch, tmp_path, capsys, {field: None}, {field: None}, False)


def _check_batch(monkeypatch, tmp_path, capsys, left, right, expected):
    row = {"status": "finished", "semantic": "a" * 64, "winners": [0], "decisions": 0}
    monkeypatch.setattr(check, "play_alone", lambda *args: {1: row, 2: row | left})
    batch = SimpleNamespace(execution=lambda: {})
    monkeypatch.setattr(check, "play_series", lambda *args: ({1: row, 2: row | right}, batch))
    jar = tmp_path / "placeholder.jar"
    jar.touch()
    output = tmp_path / "report.json"
    code = check.main(
        ["--seeds", "1-2", "--work", str(tmp_path / "run"), "--jar", str(jar), "--out", str(output)]
    )
    report = json.loads(output.read_text(encoding="utf-8"))
    stdout = capsys.readouterr().out
    count = 2 if expected else 1
    assert code == (0 if expected else 1)
    assert report["identical"] == count
    assert f"identical {count}/2" in stdout
    assert report["passed"] is expected
    assert report["status"] == ("PASS" if expected else "FAIL")
    assert report["table"][1]["identical"] is expected
