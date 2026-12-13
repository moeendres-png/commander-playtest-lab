"""Small discriminating controls for the separated usage cohorts."""

import sqlite3

from scripts.analysis.role_brackets import chulane, tam


def test_tam_excludes_unclassified_and_does_not_count_copies_twice():
    def deck(key, bracket):
        return dict(
            id=key,
            fingerprint=str(key),
            valid=True,
            bracket_reported=bracket,
            commander_category_cards=["Tam, the Possibility"],
            cards=[dict(name="Forest", quantity=99), dict(name="Tam, the Possibility", quantity=1)],
        )

    cohorts = tam([deck(1, 3), deck(2, 4), deck(3, None), deck(4, 5) | {"valid": False}])
    assert cohorts[3].counts["Forest"] == 1
    assert cohorts[4].total == 1
    assert cohorts[5].fraction("Forest") == "UNKNOWN"
    assert cohorts[3].fraction("Island") == "0/1"


def test_chulane_separates_sources_and_drops_incomplete_and_duplicate_lists():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE corpus_deck(deck_id,platform,duplicate_of);
    CREATE TABLE corpus_cohort(deck_id,cohort);
    CREATE TABLE corpus_deck_card(deck_id,oracle_id,section);
    CREATE TABLE commander_binding(kind,key,commander_name);
    INSERT INTO corpus_deck VALUES ('a','edhrec',NULL),('b','edhrec','a'),
    ('c','archidekt',NULL),('d','edhrec',NULL),('e','edhrec',NULL);
    INSERT INTO corpus_cohort SELECT deck_id,'bracket:4' FROM corpus_deck;
    INSERT INTO commander_binding SELECT 'corpus_deck',deck_id,'Chulane, Teller of Tales'
    FROM corpus_deck WHERE deck_id!='e';
    INSERT INTO corpus_deck_card SELECT deck_id,'id','main' FROM corpus_deck;
    INSERT INTO corpus_deck_card VALUES ('d',NULL,'main'),('a','excluded','sideboard');
    """)
    groups = chulane(db)
    assert groups["edhrec", 4].fraction("id") == "1/1"
    assert groups["edhrec", 4].fraction("excluded") == "0/1"
    assert groups["archidekt", 4].fraction("id") == "1/1"
    assert groups["edhrec", 3].fraction("id") == "UNKNOWN"
