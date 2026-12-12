"""#2254 evidence ordering: pure policy matrix and projection binding."""

from __future__ import annotations

import sqlite3
from fractions import Fraction

import pytest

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


FOILTILT = "https://decks.foiltilt.com/treaty-violation/"
NERD = "https://www.nerdleagues.com/blog/tam-the-possibility-edh-deck-guide"


def seed_order_source(db, spec):
    # Observation rows are synthetic; their source envelope is the one
    # produced by the actual importer for a frozen public source.
    source_id = f"src:{spec.digest[:16]}"
    db.execute(
        "INSERT INTO source(source_id, title, sha256, data_class, snapshot_date, imported_at) "
        "VALUES (?, ?, ?, 'ORIGINAL_SOURCE', ?, ?) ON CONFLICT(source_id) DO NOTHING",
        (source_id, spec.title, spec.digest, spec.day, spec.day),
    )
    return source_id


def _db():
    db = sqlite3.connect(":memory:")
    db.executescript(
        """
        CREATE TABLE observation (cohort TEXT, card_name TEXT, metric TEXT,
          numerator INTEGER, denominator INTEGER, snapshot TEXT, oracle_id TEXT,
          url TEXT, bracket_reported TEXT, role TEXT, data_class TEXT, source_id TEXT);
        CREATE TABLE source (source_id TEXT PRIMARY KEY, sha256 TEXT, title TEXT,
          data_class TEXT, snapshot_date TEXT, imported_at TEXT);
        CREATE TABLE commander_binding (kind TEXT, key TEXT, commander_name TEXT);
        """
    )
    from commander_lab.studio.tam_import import TAM_COMMANDER_NAME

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
    _insert(
        db, "tam:edhrec_bracket:4", "Command Tower", "inclusion_pct", 199, 209, "2026-11-17", None
    )
    _insert(
        db, "tam:edhrec_bracket:3", "Command Tower", "inclusion_pct", 729, 769, "2026-11-17", None
    )
    _insert(db, "tam:edhrec_bracket:5", "Other", "inclusion_pct", 5, 10, "2026-11-17", None)
    _insert(
        db,
        "tam:guide:foiltilt",
        "Command Tower",
        "guide_recommendation",
        None,
        None,
        "2026-12-11",
        TOWER,
        url=FOILTILT,
        bracket="4",
    )
    _insert(
        db,
        "tam:guide:nerd_leagues",
        "Rhystic Study",
        "guide_recommendation",
        None,
        None,
        "2026-12-11",
        RHYSTIC,
        url=NERD,
        bracket="4",
    )
    _insert(
        db,
        "tam:guide:nerd_leagues",
        "Rhystic Study",
        "guide_conditional",
        None,
        None,
        "2026-12-11",
        RHYSTIC,
        url=NERD,
        bracket="3",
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
    db = _db()
    _insert(
        db,
        "tam:edhrec_bracket:4",
        "Command Tower",
        "inclusion_pct",
        209,
        209,
        "2026-11-17",
        "cccccccc-cccc-cccc-cccc-cccccccccccc",
    )
    result, available = projection.ordering_for(
        db, {"0895c9b7-ae7d-4bb3-af17-3b75deb50a25": "Command Tower"}
    )
    assert available
    tower = result["0895c9b7-ae7d-4bb3-af17-3b75deb50a25"]
    assert tower.key == Fraction(297, 229) + Fraction(1, 4)
    assert tower.brackets[1].selected.n == 199


def _insert(
    db,
    cohort,
    name,
    metric,
    n,
    total,
    snapshot,
    oracle_id,
    url=None,
    *,
    source_id=None,
    bracket=None,
):
    from commander_lab.studio.tam_import import OBSERVED_THEME_DATA_CLASS

    if source_id is None:
        spec = projection._COHORT_SOURCES.get(cohort, projection._GUIDE_PACKS[2])
        source_id = seed_order_source(db, spec)
    db.execute(
        "INSERT INTO observation(cohort, card_name, metric, numerator, denominator, snapshot, "
        "oracle_id, url, bracket_reported, role, data_class, source_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            cohort,
            name,
            metric,
            n,
            total,
            snapshot,
            oracle_id,
            url,
            bracket,
            None,
            OBSERVED_THEME_DATA_CLASS,
            source_id,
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
        url=FOILTILT,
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
    def guide_db(name, oracle_id):
        db = _db()
        db.execute("DELETE FROM observation")
        _insert(
            db,
            "tam:guide:foiltilt",
            name,
            "guide_recommendation",
            None,
            None,
            "2026-12-11",
            oracle_id,
            url=FOILTILT,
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
    db = _db()
    db.execute("DELETE FROM observation")
    db.execute("ALTER TABLE observation ADD COLUMN card_id TEXT")
    db.execute("CREATE TABLE card (card_id TEXT, oracle_id TEXT, oracle_name TEXT)")
    db.execute("INSERT INTO card VALUES ('linked-wrong', ?, 'Rhystic Study')", (RHYSTIC,))
    cohort = "tam:edhrec_bracket:4"
    spec = projection._COHORT_SOURCES[cohort]
    wrong_id = "src:bbbbbbbbbbbbbbbb"
    db.execute(
        "INSERT INTO source VALUES (?, ?, ?, 'ORIGINAL_SOURCE', ?, ?)",
        (wrong_id, spec.digest, spec.title, spec.day, spec.day),
    )
    _insert(
        db, cohort, "Command Tower", "inclusion_pct", 209, 209, spec.day, None, source_id=wrong_id
    )
    _insert(db, cohort, "Command Tower", "inclusion_pct", 209, 209, spec.day, None)
    db.execute(
        "UPDATE observation SET card_id = 'linked-wrong' WHERE source_id = ?",
        (seed_order_source(db, spec),),
    )
    _insert(
        db,
        "tam:guide:foiltilt",
        "Command Tower",
        "guide_recommendation",
        None,
        None,
        "2026-12-11",
        TOWER,
        url=FOILTILT.replace("https:", "http:"),
    )
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert not available and result[TOWER].key == 0
    db.execute("UPDATE observation SET url = ? WHERE metric = 'guide_recommendation'", (FOILTILT,))
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available and result[TOWER].key == Fraction(1, 4)
    assert result[TOWER].guide_relations[0].url == FOILTILT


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


@pytest.mark.parametrize(
    "discard_provenance",
    (
        "ALTER TABLE observation DROP COLUMN source_id",
        "DROP TABLE source",
        "ALTER TABLE source DROP COLUMN data_class",
        "UPDATE observation SET source_id = NULL",
        "UPDATE source SET sha256 = NULL",
    ),
)
def test_projection_cannot_rank_without_provenance(discard_provenance):
    db = _db()
    db.execute(discard_provenance)
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert not available
    assert result[TOWER].key == 0
    assert result[TOWER].guide_relations == ()
    assert all(bracket.selected is None for bracket in result[TOWER].brackets)


@pytest.mark.parametrize(
    "invalid", ("https://", "https://[example.test", "https://example.test:bad")
)
def test_invalid_guide_citation_does_not_remove_other_sources(invalid):
    db = _db()
    db.execute("UPDATE observation SET url = ? WHERE cohort = 'tam:guide:foiltilt'", (invalid,))
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available  # independent HTTPS failures cannot suppress valid measured inclusion
    assert result[TOWER].key == Fraction(297, 229)
    assert result[TOWER].guide_relations == ()


def test_only_the_exact_cohort_source_contributes():
    db = _db()
    b3 = seed_order_source(db, projection._EDHREC_SOURCES[3])
    _insert(
        db,
        "tam:edhrec_bracket:4",
        "Command Tower",
        "inclusion_pct",
        209,
        209,
        "2026-11-17",
        TOWER,
        source_id=b3,
    )
    candidate = {TOWER: "Command Tower"}
    result, available = projection.ordering_for(db, candidate)
    assert available and result[TOWER].brackets[1].selected.n == 199
    assert result[TOWER].key == Fraction(297, 229) + Fraction(1, 4)
    b4 = seed_order_source(db, projection._EDHREC_SOURCES[4])
    db.execute(
        "UPDATE source SET title = 'Separate inventory', data_class = 'NORMALIZED_SOURCE', "
        "snapshot_date = '2022-01-01' WHERE source_id = ?",
        (b4,),
    )
    result, available = projection.ordering_for(db, candidate)
    assert available and result[TOWER].brackets[1].selected is None
    assert result[TOWER].key == Fraction(728, 789) + Fraction(1, 4)
    assert result[TOWER].winning_bracket == 3


def test_guide_scope_requires_exact_part_citation_and_capture():
    db = _db()
    wrong_part = seed_order_source(db, projection._GUIDE_PACKS[1])
    db.execute(
        "UPDATE observation SET source_id = ? WHERE cohort = 'tam:guide:foiltilt'", (wrong_part,)
    )
    _insert(
        db,
        "tam:guide:foiltilt",
        "Command Tower",
        "guide_recommendation",
        None,
        None,
        "2026-12-11",
        TOWER,
        url=NERD,
    )
    _insert(
        db,
        "tam:guide:foiltilt",
        "Command Tower",
        "guide_recommendation",
        None,
        None,
        "2026-12-12",
        TOWER,
        url=FOILTILT,
    )
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available and result[TOWER].key == Fraction(297, 229)
    assert result[TOWER].guide_relations == ()
    _insert(
        db,
        "tam:guide:foiltilt",
        "Command Tower",
        "guide_recommendation",
        None,
        None,
        "2026-12-11",
        TOWER,
        url=FOILTILT,
    )
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available and result[TOWER].key == Fraction(297, 229) + Fraction(1, 4)
    (relation,) = result[TOWER].guide_relations
    assert relation.source == "foiltilt" and relation.url == FOILTILT


def test_frozen_registry_matches_public_source_bytes_and_actual_guide_parts():
    import hashlib
    import json
    from pathlib import Path

    directory = Path(__file__).resolve().parents[2] / "data/research/tam_evidence_20261211"
    observed = {}
    sources = tuple(projection._EDHREC_SOURCES.values()) + tuple(projection._GUIDE_PACKS.values())
    assert len(sources) == 5
    for spec in sources:
        assert hashlib.sha256((directory / spec.title).read_bytes()).hexdigest() == spec.digest
    guide_packs = tuple(projection._GUIDE_PACKS.items())
    assert len(guide_packs) == 2
    for part, spec in guide_packs:
        data = json.loads((directory / spec.title).read_bytes())
        assert data["part"] == part and data["retrieved_at"] == spec.day
        rows = data["recommendations"]
        assert rows
        for row in rows:
            parts, citations = observed.setdefault(row["source"], (set(), set()))
            parts.add(part)
            citations.add(row["url"])
    assert observed == {
        source: (set(parts), {url}) for source, (parts, url) in projection._GUIDE_CITATIONS.items()
    }
    combined = hashlib.sha256()
    parts = sorted(directory.glob("tam_archidekt_decks_*.json"))
    assert len(parts) == 10
    for part in parts:
        combined.update(part.name.encode("utf-8"))
        combined.update(part.read_bytes())
    assert combined.hexdigest() == projection._ARCHIDEKT_SOURCE.digest


@pytest.mark.parametrize(
    "column,value",
    [
        ("title", "An unrelated import"),
        ("data_class", "NORMALIZED_SOURCE"),
        ("snapshot_date", "2026-11-18"),
    ],
)
def test_each_source_metadata_field_is_independently_required(column, value):
    db = _db()
    b4 = seed_order_source(db, projection._EDHREC_SOURCES[4])
    db.execute(f"UPDATE source SET {column} = ? WHERE source_id = ?", (value, b4))
    result, available = projection.ordering_for(db, {TOWER: "Command Tower"})
    assert available and result[TOWER].winning_bracket == 3
    assert result[TOWER].brackets[1].selected is None
