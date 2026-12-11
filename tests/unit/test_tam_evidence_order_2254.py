"""#2254 evidence ordering: pure policy matrix and projection binding."""

from __future__ import annotations

import sqlite3
from fractions import Fraction

from commander_lab.studio import tam_evidence_order as order
from commander_lab.studio import tam_evidence_projection as projection


def row(source="edhrec", bracket=3, n=50, total=100, **kw):
    return order.CohortRow(source=source, bracket=bracket, n=n, total=total, **kw)


def guide(kind="recommended", source="a", url="https://example.test/a"):
    return order.GuideRelation(source=source, url=url, kind=kind)


def test_equal_support_weights_and_max_not_sum():
    result = order.evaluate((row(bracket=3), row(bracket=4), row(bracket=5)), (guide(),))
    assert [b.contribution for b in result.brackets] == [
        Fraction(49, 120),
        Fraction(49, 80),
        Fraction(49, 60),
    ]
    assert result.key == Fraction(16, 15)
    assert result.winning_bracket == 5


def test_gates_thin_singleton_zero():
    cases = [
        (row(n=19, total=19), "thin_cohort"),
        (row(n=1, total=769), "singleton"),
        (row(n=0, total=769), "recorded_zero"),
        (row(n=10, total=10, bracket=5), "thin_cohort"),
        (row(n=None, total=769, status="unknown"), "unknown"),
        (row(n=20, total=61, status="lower_bound"), "lower_bound"),
    ]
    for cohort, reason in cases:
        result = order.evaluate((cohort,), ())
        bracket = result.brackets[cohort.bracket - 3]
        assert bracket.reason == reason and bracket.contribution == 0
        assert result.key == 0 and result.winning_bracket is None


def test_minimum_qualifying_and_exact_tie():
    assert order.evaluate((row(n=2, total=20),), ()).key == Fraction(1, 40)
    tied = order.evaluate(
        (
            row(bracket=3, n=31, total=40),
            row(bracket=4, n=21, total=40),
            row(bracket=5, n=16, total=40),
        ),
        (guide(),),
    )
    assert tied.key == Fraction(3, 4) and tied.winning_bracket == 3


def test_edhrec_precedence_no_fallback_after_recorded():
    result = order.evaluate((row(n=2, total=769), row(source="archidekt", n=61, total=61)), ())
    assert result.key == Fraction(1, 789)
    assert result.brackets[0].selected.source == "edhrec"
    assert result.brackets[0].alternatives[0].source == "archidekt"
    zero = order.evaluate((row(n=0, total=769), row(source="archidekt", n=61, total=61)), ())
    assert zero.key == 0


def test_archidekt_fallback_only_when_attested():
    missing = row(n=None, total=769, status="unknown")
    attested = order.evaluate((missing, row(source="archidekt", bracket=4, n=14, total=24)), ())
    assert attested.brackets[1].contribution == Fraction(39, 88)
    unattested = order.evaluate(
        (missing, row(source="archidekt", n=20, total=61, attested=False)), ()
    )
    assert unattested.key == 0
    assert unattested.brackets[0].reason == "unattested"


def test_guide_cap_and_conflict_suppression():
    many = tuple(guide(source=str(i), url=f"https://example.test/{i}") for i in range(7))
    assert order.evaluate((), many).key == Fraction(1, 4)
    conflict = (guide(), guide(kind="conditional"))
    result = order.evaluate((), conflict)
    assert result.key == 0 and result.guide_conflict
    restored = order.evaluate((), (*conflict, guide(source="b", url="https://example.test/b")))
    assert restored.key == Fraction(1, 4)
    for kind in ("conditional", "mention", "recommended_cut"):
        assert order.evaluate((), (guide(kind=kind),)).key == 0


def test_duplicate_cohort_rows_dedupe_exact_and_reject_conflicts():
    exact = order.evaluate((row(), row()), ())
    assert exact.key == Fraction(49, 120)
    assert exact.brackets[0].alternatives == ()
    conflict = order.evaluate((row(n=50), row(n=51)), ())
    assert conflict.key == 0
    assert conflict.brackets[0].reason == "unknown"
    assert len(conflict.brackets[0].alternatives) == 2
    # Input order must not decide which conflicting row wins.
    reversed_conflict = order.evaluate((row(n=51), row(n=50)), ())
    assert reversed_conflict.key == 0
    assert reversed_conflict.brackets[0].reason == "unknown"


def test_real_fixture_command_tower_and_tomik():
    tower = order.evaluate(
        (row(n=729, total=769), row(bracket=4, n=199, total=209), row(bracket=5, n=10, total=10)),
        (guide(),),
    )
    assert tower.key == Fraction(297, 229) + Fraction(1, 4)
    tomik = order.evaluate((row(n=272, total=763), row(bracket=4, n=57, total=209)), (guide(),))
    assert tomik.brackets[0].contribution == Fraction(271, 783)
    assert tomik.key == Fraction(84, 229) + Fraction(1, 4)


def _db():
    db = sqlite3.connect(":memory:")
    db.executescript(
        """
        CREATE TABLE observation (cohort TEXT, card_name TEXT, metric TEXT,
          numerator INTEGER, denominator INTEGER, snapshot TEXT, oracle_id TEXT,
          url TEXT, bracket_reported TEXT, role TEXT, data_class TEXT);
        CREATE TABLE commander_binding (kind TEXT, key TEXT, commander_name TEXT);
        """
    )
    from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME

    for cohort in (
        "tam:edhrec_bracket:3",
        "tam:edhrec_bracket:4",
        "tam:edhrec_bracket:5",
        "tam:guide:foiltilt",
        "tam:guide:nerd_leagues",
    ):
        db.execute(
            "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?)",
            (cohort, TAM_COMMANDER_NAME),
        )
    rows = [
        (
            "tam:edhrec_bracket:4",
            "Command Tower",
            "inclusion_pct",
            199,
            209,
            "2026-11-17",
            None,
            None,
            None,
            None,
        ),
        (
            "tam:edhrec_bracket:3",
            "Command Tower",
            "inclusion_pct",
            729,
            769,
            "2026-11-17",
            None,
            None,
            None,
            None,
        ),
        (
            "tam:edhrec_bracket:5",
            "Other",
            "inclusion_pct",
            5,
            10,
            "2026-11-17",
            None,
            None,
            None,
            None,
        ),
        (
            "tam:guide:foiltilt",
            "Command Tower",
            "guide_recommendation",
            None,
            None,
            "2026-12-11",
            "0895c9b7-ae7d-4bb3-af17-3b75deb50a25",
            "https://example.test/foil",
            "4",
            None,
        ),
        (
            "tam:guide:nerd_leagues",
            "Rhystic Study",
            "guide_recommendation",
            None,
            None,
            "2026-12-11",
            "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "https://example.test/nl",
            "4",
            None,
        ),
        (
            "tam:guide:nerd_leagues",
            "Rhystic Study",
            "guide_conditional",
            None,
            None,
            "2026-12-11",
            "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "https://example.test/nl",
            "3",
            None,
        ),
    ]
    db.executemany(
        "INSERT INTO observation VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [(*r, OBSERVED_THEME_DATA_CLASS) for r in rows],
    )
    return db


def test_projection_binds_oracle_id_and_conflict():
    db = _db()
    cards = {
        "0895c9b7-ae7d-4bb3-af17-3b75deb50a25": "Command Tower",
        "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa": "Rhystic Study",
        "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb": "Absent Card",
    }
    result, available = projection.ordering_for(db, cards)
    assert available
    tower = result["0895c9b7-ae7d-4bb3-af17-3b75deb50a25"]
    assert tower.key == Fraction(297, 229) + Fraction(1, 4)
    assert tower.brackets[2].reason == "unknown"
    assert tower.brackets[2].selected.total == 10
    rhystic = result["aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"]
    assert rhystic.guide_component == 0 and rhystic.guide_conflict
    absent = result["bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"]
    assert absent.key == 0
    assert all(b.reason == "unknown" for b in absent.brackets)


def test_projection_foreign_oracle_id_never_binds_by_name():
    from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS

    db = _db()
    # Same canonical name, but a stored foreign Oracle ID: this row belongs
    # to another identity and must not supply Command Tower evidence.
    db.execute(
        "INSERT INTO observation VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            "tam:edhrec_bracket:4",
            "Command Tower",
            "inclusion_pct",
            209,
            209,
            "2026-11-17",
            "cccccccc-cccc-cccc-cccc-cccccccccccc",
            None,
            None,
            None,
            OBSERVED_THEME_DATA_CLASS,
        ),
    )
    result, available = projection.ordering_for(
        db, {"0895c9b7-ae7d-4bb3-af17-3b75deb50a25": "Command Tower"}
    )
    assert available
    tower = result["0895c9b7-ae7d-4bb3-af17-3b75deb50a25"]
    assert tower.key == Fraction(297, 229) + Fraction(1, 4)
    assert tower.brackets[1].selected.n == 199
