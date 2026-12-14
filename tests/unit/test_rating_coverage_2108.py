import pytest
from scripts.analysis import rating_coverage_2108 as r

ROW = dict(name="A", faces=["A"], reason="test", role="test", review="reviewed", h_working=0)
CARD = dict(
    name="A",
    legalities={"commander": "legal"},
    games=["mtgo"],
    type_line="Creature",
    power="2",
    toughness="2",
    mana_cost="{2}",
    layout="normal",
    keywords=[],
    oracle_text="",
    color_identity=[],
)


@pytest.mark.parametrize(
    "delta,source,action",
    [
        ({}, "matched", "retain_reviewed"),
        ({"review": "single"}, "matched", "retain_single"),
        ({"review": "single", "h_working": None, "status": "HOLD"}, "matched", "hold"),
        ({"reason": " "}, "matched", "check_support"),
        ({"h_working": None}, "matched", "missing"),
        ({}, "missing_source", "check_facts"),
    ],
)
def test_route(delta, source, action):
    assert r.route(ROW | delta, source) == action


@pytest.mark.parametrize(
    "delta,paper,expected",
    [
        ({}, "ja", "vanilla"),
        ({"power": None}, "ja", "no_rules_text"),
        ({"oracle_text": "test"}, "ja", "paper_via_supplement"),
        ({"oracle_text": "test"}, "unbekannt", "paper_check"),
        ({"name": "B"}, "ja", "name_conflict"),
        ({"legalities": {"commander": "banned"}}, "ja", "legality_check"),
        ({"color_identity": ["U"]}, "ja", "colour_conflict"),
    ],
)
def test_fact(delta, paper, expected):
    assert r.eligibility(ROW, CARD | delta, CARD, paper) == expected


def test_hold_and_collision():
    with pytest.raises(ValueError):
        r.route(ROW | {"status": "HOLD"}, "matched")
    with pytest.raises(ValueError):
        r.index([b'{"deck":"tam","oracle_id":"id"}'] * 2)


def test_missing_reverse_text():
    front = {"name": "A", "type_line": "Creature", "oracle_text": "test"}
    back = {"name": "B", "type_line": "Creature"}
    card = CARD | {"card_faces": [front, back]}
    row = ROW | {"faces": ["A", "B"]}
    assert r.eligibility(row, card, CARD, "ja") == "no_rules_text"
    assert r.route(row, "no_rules_text") == "check_facts"


@pytest.mark.parametrize(
    "card,paper,label",
    [
        (None, None, "unknown"),
        (CARD, "unbekannt", "unknown"),
        (CARD, "ja", "supplement_only"),
        (CARD | {"games": ["paper"]}, "ja", "oracle"),
    ],
)
def test_paper_source(card, paper, label):
    provenance = r.paper_source(card, paper)
    assert provenance == label
    entry = ("rc2", "land", "single", "missing_source", "check_facts", False, provenance)
    totals = r.report({("tam", "test", r.VERSION): entry})
    assert totals["supplement_only"] == ({"tam": 1} if label == "supplement_only" else {})


def test_reject_modified_input(tmp_path):
    p = tmp_path / "altered"
    p.write_bytes(b"changed")
    with pytest.raises(ValueError, match="STOP"):
        r.ledger([p] * 5)
