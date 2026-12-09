"""Contract checks for the standalone TAM printed-ability finder."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build_tam_ability_finder.py"


def _card(name, card_type, text, oracle_id, **extra):
    return {
        "object": "card",
        "name": name,
        "type_line": card_type,
        "oracle_text": text,
        "oracle_id": oracle_id,
        **extra,
    }


def _face(name, card_type, text):
    return {"name": name, "type_line": card_type, "oracle_text": text}


def _snapshot(path, *cards):
    path.write_text(
        "".join(json.dumps(card, ensure_ascii=False) + "\n" for card in cards),
        encoding="utf-8",
    )


def _run(source, output, *extra):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(source), str(output), *extra],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_export_preserves_ability_prefixes_and_card_faces(tmp_path):
    source, output = tmp_path / "cards.jsonl", tmp_path / "finder.html"
    walker, creature = "Legendary Planeswalker", "Legendary Creature"
    minus = "\N{MINUS SIGN}"
    _snapshot(
        source,
        _card(
            "Tam, the Possibility",
            creature,
            "+4: Not a Planeswalker.",
            "tam",
        ),
        _card(
            "Alphabet",
            walker + " — Example",
            f'Passive ability.\n+1: Draw <card> & keep "quotes".\n0: Add {{C}}.\n{minus}2: Exile it.',
            "a",
        ),
        _card(
            "Not the name to index // Beta",
            creature + " // " + walker,
            "",
            "b",
            card_faces=[
                _face("Not the name to index", creature, "+1: Ignore this front."),
                _face("Beta", walker, "-X: Copy target spell."),
            ],
        ),
        _card(
            "Gamma // Delta",
            walker + " // " + walker,
            "",
            "c",
            card_faces=[
                _face("Gamma", walker, "+2: Two faces count separately."),
                _face("Delta", walker, f"{minus}X: Variable loyalty."),
            ],
        ),
        _card("False type word", "Artifact — Planeswalker", "+1: Ignore this subtype.", "d"),
        _card("No matched ability", walker, "Only a static ability.", "e"),
    )
    result = _run(source, output, "--snapshot-date", "2026-12-09")
    assert result.returncode == 0, result.stderr
    page = output.read_text(encoding="utf-8")
    assert "2026-12-09" in page
    assert hashlib.sha256(source.read_bytes()).hexdigest() in page
    assert "5 Planeswalker faces in 6 input card records" in page
    assert "6 of 6 indexed ability lines" in page
    assert "+1: Draw &lt;card&gt; &amp; keep &quot;quotes&quot;." in page
    assert "0: Add {C}." in page
    assert f"{minus}2: Exile it." in page
    assert f"{minus}X: Variable loyalty." in page
    assert "-X: Copy target spell." in page
    assert '<th scope="row">Beta</th>' in page
    assert '<th scope="row">Gamma</th>' in page
    assert '<th scope="row">Delta</th>' in page
    assert all(
        forbidden not in page
        for forbidden in (
            "Tam, the Possibility",
            "Ignore this front",
            "Ignore this subtype",
            "Not the name to index",
            "Passive ability.",
            "Only a static ability.",
        )
    )
    assert page.count('data-prefix="plus"') == 2
    assert page.count('data-prefix="zero"') == 1
    assert page.count('data-prefix="minus"') == 3


def test_export_is_deterministic_and_does_not_replace_existing_file(tmp_path):
    source = tmp_path / "cards.jsonl"
    first, second = tmp_path / "one.html", tmp_path / "two.html"
    _snapshot(source, _card("Safe", "Planeswalker", "+1: Draw.", "id"))
    assert _run(source, first).returncode == 0
    assert _run(source, second).returncode == 0
    assert first.read_bytes() == second.read_bytes()
    assert "Snapshot date: not supplied" in first.read_text(encoding="utf-8")
    assert "Caller-provided Oracle JSONL" in first.read_text(encoding="utf-8")
    assert _run(source, first).returncode != 0
    assert first.read_bytes() == second.read_bytes()


@pytest.mark.parametrize(
    "extra",
    [
        "\n",
        "null\n",
        "{bad\n",
        '{"object":"card","oracle_id":"bad","name":"Bad","type_line":"Planeswalker"}\n',
        '{"object":"card","oracle_id":"bad","name":"Bad","type_line":"Planeswalker","card_faces":[]}\n',
        '{"object":"card","oracle_id":"id","name":"Duplicate","type_line":"Planeswalker","oracle_text":""}\n',
    ],
)
def test_invalid_record_does_not_produce_partial_report(tmp_path, extra):
    source, output = tmp_path / "cards.jsonl", tmp_path / "finder.html"
    _snapshot(source, _card("Valid record", "Planeswalker", "+1: Draw.", "id"))
    source.write_bytes(source.read_bytes() + extra.encode())
    result = _run(source, output)
    assert result.returncode != 0
    assert "line 2" in result.stderr
    assert not output.exists()


def test_no_matches_has_a_readable_static_explanation(tmp_path):
    source, output = tmp_path / "cards.jsonl", tmp_path / "finder.html"
    _snapshot(
        source, _card("Only Static", "Planeswalker", "Never starts with a loyalty cost.", "id")
    )
    result = _run(source, output)
    assert result.returncode == 0, result.stderr
    page = output.read_text(encoding="utf-8")
    assert "0 of 0 indexed ability lines" in page
    assert "No matching ability lines." in page
    assert "not a complete card catalog" in page


def test_unencodable_html_does_not_create_output(tmp_path):
    source, output = tmp_path / "cards.jsonl", tmp_path / "finder.html"
    raw = json.dumps(_card("Only Static", "Planeswalker", "+1: \ud800", "id"))
    source.write_text(raw + "\n", encoding="utf-8")
    assert _run(source, output).returncode != 0
    assert not output.exists()
