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
    assert len(cases) == 6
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
    assert conflict.brackets[0].reason == "conflict"
    assert len(conflict.brackets[0].alternatives) == 2
    # Input order must not decide which conflicting row wins.
    reversed_conflict = order.evaluate((row(n=51), row(n=50)), ())
    assert reversed_conflict.key == 0
    assert reversed_conflict.brackets[0].reason == "conflict"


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


def _insert(db, cohort, name, metric, n, total, snapshot, oracle_id, url=None):
    from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS

    db.execute(
        "INSERT INTO observation VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            cohort,
            name,
            metric,
            n,
            total,
            snapshot,
            oracle_id,
            url,
            None,
            None,
            OBSERVED_THEME_DATA_CLASS,
        ),
    )


TOWER = "0895c9b7-ae7d-4bb3-af17-3b75deb50a25"
RHYSTIC = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"


def test_projection_mismatched_name_id_inside_candidates_never_binds():
    # Both IDs are displayed candidates: Tower evidence carrying Rhystic's
    # ID (and vice versa for the guide) must promote neither card.
    db = _db()
    _insert(
        db,
        "tam:edhrec_bracket:4",
        "Command Tower",
        "inclusion_pct",
        209,
        209,
        "2026-11-17",
        RHYSTIC,
    )
    _insert(
        db,
        "tam:guide:foiltilt",
        "Rhystic Study",
        "guide_recommendation",
        None,
        None,
        "2026-12-11",
        TOWER,
        url="https://example.test/wrong",
    )
    result, available = projection.ordering_for(
        db, {TOWER: "Command Tower", RHYSTIC: "Rhystic Study"}
    )
    assert available
    assert result[TOWER].key == Fraction(297, 229) + Fraction(1, 4)
    assert result[TOWER].brackets[1].selected.n == 199
    # Rhystic gets neither the 209/209 cohort row nor a guide bonus.
    assert result[RHYSTIC].key == 0
    assert result[RHYSTIC].guide_component == 0


def test_projection_unassigned_identity_never_binds_by_name():
    db = _db()
    _insert(db, "tam:edhrec_bracket:4", "Absent Card", "inclusion_pct", 200, 209, "2026-11-17", "")
    result, _ = projection.ordering_for(db, {"bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb": "Absent Card"})
    absent = result["bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"]
    assert absent.key == 0
    assert absent.brackets[1].reason == "unknown"


def test_projection_guide_only_is_available_foreign_only_is_not():
    from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME

    def guide_db(name, oracle_id):
        db = sqlite3.connect(":memory:")
        db.executescript(
            "CREATE TABLE observation (cohort TEXT, card_name TEXT, metric TEXT,"
            " numerator INTEGER, denominator INTEGER, snapshot TEXT, oracle_id TEXT,"
            " url TEXT, bracket_reported TEXT, role TEXT, data_class TEXT);"
            "CREATE TABLE commander_binding (kind TEXT, key TEXT, commander_name TEXT);"
        )
        db.execute(
            "INSERT INTO commander_binding VALUES ('observation_cohort', 'tam:guide:x', ?)",
            (TAM_COMMANDER_NAME,),
        )
        db.execute(
            "INSERT INTO observation VALUES ('tam:guide:x', ?, 'guide_recommendation',"
            " NULL, NULL, '2026-12-11', ?, 'https://example.test/x', NULL, NULL, ?)",
            (name, oracle_id, OBSERVED_THEME_DATA_CLASS),
        )
        return db

    result, available = projection.ordering_for(
        guide_db("Command Tower", TOWER), {TOWER: "Command Tower"}
    )
    assert available and result[TOWER].key == Fraction(1, 4)
    # Name/ID contradiction: no bonus and no availability claim.
    result, available = projection.ordering_for(
        guide_db("Rhystic Study", TOWER), {TOWER: "Command Tower"}
    )
    assert not available and result[TOWER].key == 0


def test_projection_conflicting_denominators_and_snapshots_quarantine():
    db = _db()
    # Bracket 3: tied modal denominators (769 vs 100) in one snapshot.
    _insert(db, "tam:edhrec_bracket:3", "Other", "inclusion_pct", 50, 100, "2026-11-17", None)
    # Bracket 4: a second snapshot appears.
    _insert(db, "tam:edhrec_bracket:4", "Other", "inclusion_pct", 100, 209, "2026-12-01", None)
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available  # bracket 5 nominal remains admissible
    tower = result[TOWER]
    assert tower.key == Fraction(1, 4)  # guide only; B3/B4 quarantined
    assert tower.brackets[0].reason == tower.brackets[1].reason == "conflict"
    for bracket in (tower.brackets[0], tower.brackets[1]):
        assert bracket.reason == "conflict" and bracket.contribution == 0
        assert bracket.selected.snapshot_date is None
        assert bracket.selected.n is None and bracket.selected.total is None
        assert not bracket.selected.attested
        assert "quarantined" in bracket.selected.classification


def test_projection_nominal_ignores_unbound_commander_rows():
    db = _db()
    # Rows for a cohort bound to another commander must not set the nominal.
    db.execute(
        "INSERT INTO commander_binding VALUES ('observation_cohort',"
        " 'tam:edhrec_bracket:5', 'Someone Else')"
    )
    result, _ = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert result[TOWER].brackets[2].reason == "unknown"
    assert result[TOWER].brackets[2].selected is None


def test_conflict_row_attests_no_arbitrary_snapshot():
    result = order.evaluate(
        (row(n=50, snapshot_date="2026-11-17"), row(n=51, snapshot_date="2026-12-01")),
        (),
    )
    selected = result.brackets[0].selected
    assert result.brackets[0].reason == "conflict"
    assert selected.snapshot_date is None and not selected.attested
    assert "unverified" in selected.classification
    assert len(result.brackets[0].alternatives) == 2


def test_projection_catalog_agreement_and_face_ambiguity():
    db = _db()
    db.executescript("CREATE TABLE scryfall_card (oracle_id TEXT, name TEXT, front_name TEXT);")
    db.executemany(
        "INSERT INTO scryfall_card VALUES (?,?,?)",
        [
            (TOWER, "Command Tower", "Command Tower"),
            (RHYSTIC, "Rhystic Study", "Rhystic Study"),
            ("dddddddd-dddd-dddd-dddd-dddddddddddd", "Fire // Ice", "Fire"),
            ("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee", "Fire", "Fire"),
        ],
    )
    result, _ = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert result[TOWER].key == Fraction(297, 229) + Fraction(1, 4)
    # Catalog says TOWER is another card: stored rows no longer bind.
    db.execute("UPDATE scryfall_card SET name = 'Other Tower' WHERE oracle_id = ?", (TOWER,))
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert result[TOWER].key == 0 and not available
    assert result[TOWER].brackets[1].selected is None
    # Name-only row for a face-ambiguous name never binds.
    _insert(db, "tam:edhrec_bracket:4", "Fire", "inclusion_pct", 200, 209, "2026-11-17", None)
    result, _ = projection.ordering_for(db, {"eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee": "Fire"})
    fire = result["eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"]
    assert fire.key == 0 and fire.brackets[1].reason == "unknown"


def test_conflict_quarantine_blocks_archidekt_fallback_and_unattested_edhrec():
    conflicted = order.evaluate(
        (row(n=50), row(n=51), row(source="archidekt", n=61, total=61)),
        (),
    )
    assert conflicted.key == 0
    assert conflicted.brackets[0].reason == "conflict"
    assert conflicted.brackets[0].selected.source == "edhrec"
    unattested = order.evaluate((row(attested=False),), ())
    assert unattested.key == 0
    assert unattested.brackets[0].reason == "unattested"


def test_projection_invalid_or_inconsistent_rows_never_declare_availability():
    db = _db()
    # Remove every admissible row: only a malformed count and a name/ID
    # contradiction remain, so no nominal, bound row or guide may claim
    # availability and the default order must stand.
    db.execute("DELETE FROM observation")
    _insert(
        db, "tam:edhrec_bracket:3", "Command Tower", "inclusion_pct", 999, 10, "2026-11-17", None
    )
    _insert(
        db,
        "tam:edhrec_bracket:3",
        "Command Tower",
        "inclusion_pct",
        700,
        769,
        "not-a-date",
        None,
    )
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert not available
    assert result[TOWER].key == 0
    assert result[TOWER].brackets[0].reason == "unknown"
    assert result[TOWER].brackets[0].selected.n is None


def test_projection_nominal_provenance_and_duplicate_bindings_do_not_multiply():
    from commander_lab.studio.tam_import import TAM_COMMANDER_NAME

    db = _db()
    # Duplicate binding rows must not multiply observations in the modal
    # count: bracket 5 stays a single 5/10 row, labelled as modal nominal.
    db.execute(
        "INSERT INTO commander_binding VALUES ('observation_cohort', 'tam:edhrec_bracket:5', ?)",
        (TAM_COMMANDER_NAME,),
    )
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available
    unknown = result[TOWER].brackets[2].selected
    assert unknown.total == 10 and unknown.n is None
    assert "modal among commander-bound rows" in unknown.classification
    assert "(1 rows carry it)" in unknown.classification


def test_projection_source_digest_link_and_guide_url_gates():
    from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME

    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE observation (cohort TEXT, card_name TEXT, metric TEXT,"
        " numerator INTEGER, denominator INTEGER, snapshot TEXT, oracle_id TEXT,"
        " url TEXT, bracket_reported TEXT, role TEXT, data_class TEXT,"
        " source_id TEXT, card_id TEXT);"
        "CREATE TABLE commander_binding (kind TEXT, key TEXT, commander_name TEXT);"
        "CREATE TABLE source (source_id TEXT, sha256 TEXT);"
        "CREATE TABLE card (card_id TEXT, oracle_id TEXT, oracle_name TEXT);"
    )
    digest = "a" * 64
    db.execute("INSERT INTO source VALUES (?, ?)", (f"src:{digest[:16]}", digest))
    db.execute("INSERT INTO source VALUES ('src:bbbbbbbbbbbbbbbb', ?)", ("c" * 64,))
    for cohort in ("tam:edhrec_bracket:4", "tam:guide:x"):
        db.execute(
            "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?)",
            (cohort, TAM_COMMANDER_NAME),
        )
    db.execute(
        "INSERT INTO card VALUES ('linked-wrong', ?, 'Rhystic Study')",
        (RHYSTIC,),
    )
    rows = [
        # Digest does not match its source ID: inadmissible.
        (
            "tam:edhrec_bracket:4",
            "Command Tower",
            "inclusion_pct",
            209,
            209,
            "2026-11-17",
            None,
            None,
            "src:bbbbbbbbbbbbbbbb",
            None,
        ),
        # Linked collection card contradicts the stored identity.
        (
            "tam:edhrec_bracket:4",
            "Command Tower",
            "inclusion_pct",
            209,
            209,
            "2026-11-17",
            None,
            None,
            f"src:{digest[:16]}",
            "linked-wrong",
        ),
        # Non-https guide citation: inadmissible.
        (
            "tam:guide:x",
            "Command Tower",
            "guide_recommendation",
            None,
            None,
            "2026-12-11",
            TOWER,
            "http://example.test/x",
            f"src:{digest[:16]}",
            None,
        ),
    ]
    db.executemany(
        "INSERT INTO observation VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            (
                c,
                name,
                metric,
                n,
                total,
                snap,
                oid,
                url,
                None,
                None,
                OBSERVED_THEME_DATA_CLASS,
                source,
                card,
            )
            for c, name, metric, n, total, snap, oid, url, source, card in rows
        ],
    )
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert not available
    assert result[TOWER].key == 0
    # The same guide row over https with attested source binds and is
    # available on guide evidence alone.
    db.execute("UPDATE observation SET url = 'https://example.test/x' WHERE metric LIKE 'guide%'")
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available and result[TOWER].key == Fraction(1, 4)
    assert result[TOWER].guide_relations[0].url == "https://example.test/x"


def test_projection_local_card_name_conflict_blocks_name_only_binding():
    db = _db()
    db.execute("CREATE TABLE card (card_id TEXT, oracle_id TEXT, oracle_name TEXT)")
    db.execute(
        "INSERT INTO card VALUES ('other', ?, 'Command Tower')",
        (RHYSTIC,),
    )
    result, _ = projection.ordering_for(db, {TOWER: "Command Tower"})
    # The local card contradicts the stored name/ID pairing, so neither the
    # name-only cohort rows nor the guide relation bind to this candidate.
    assert result[TOWER].key == 0
    assert result[TOWER].brackets[1].reason == "unknown"
    assert result[TOWER].brackets[1].selected.n is None
