"""TAM-only evidence order: synthetic deck lists, not owner or source data."""

from datetime import date
from uuid import UUID

import pytest

from commander_lab.studio import tam_evidence_order as ranking
from commander_lab.studio.tam_import import TAM_COMMANDER_NAME

_DAY = date(2026, 12, 10)


def _oid(number):
    return str(UUID(int=number))


_TAM, _CHULANE, _CARD, _SECOND, _GUIDE_CARD, _BASIC = (_oid(i) for i in range(1, 7))
_CATALOG = frozenset({_CARD, _SECOND, _GUIDE_CARD})


def _deck(index, *, cards=(), labels=(3,), commander=_TAM):
    return ranking.DeckObservation(
        commander,
        ((_BASIC, 98 - len(cards)), (_oid(1000 + index), 1), *((c, 1) for c in cards)),
        labels,
    )


def _cohort(bracket, *, total=50, hits=0, start=0, card=_CARD, decks=None, **metadata):
    return ranking.CohortObservation(
        **{
            "bracket": bracket,
            "cohort_id": f"synthetic-b{bracket}",
            "source_label": "Synthetic audited fixture",
            "snapshot_date": _DAY,
            "coverage_complete": True,
            "card_conditioned": False,
            "decks": tuple(
                _deck(start + j, cards=(card,) if j < hits else (), labels=(bracket,))
                for j in range(total)
            )
            if decks is None
            else tuple(decks),
            **metadata,
        }
    )


def _project(*cohorts, guides=()):
    return ranking.project(
        tam_oracle_id=_TAM,
        known_card_ids=_CATALOG,
        cohorts=cohorts,
        guide_notes=guides,
    )


def _guide(relationship="recommended", **fields):
    return ranking.GuideObservation(
        **{
            "oracle_id": _GUIDE_CARD,
            "source_id": "test-primer",
            "source_label": "Synthetic guide",
            "author": "Synthetic author",
            "locator": "Individual card section",
            "observed_on": _DAY,
            "relationship": relationship,
            **fields,
        }
    )


def _rows(evidence, oid=_CARD):
    return {row.bracket: row for row in evidence.for_card(oid).brackets}


@pytest.mark.parametrize("high_bracket", [4, 5])
def test_each_high_bracket_amplifies_comparable_confirmed_b3_support(high_bracket):
    evidence = _project(
        _cohort(3, hits=12),
        _cohort(high_bracket, hits=12, start=100, card=_SECOND),
    )
    b3, high = _rows(evidence)[3], _rows(evidence, _SECOND)[high_bracket]
    assert b3.support_band == high.support_band > 0
    assert evidence.for_card(_SECOND).order_key > evidence.for_card(_CARD).order_key > (0, 0, 0)
    assert (b3.n, b3.total, b3.cohort_id, b3.source_label, b3.snapshot_date) == (
        12,
        50,
        "synthetic-b3",
        "Synthetic audited fixture",
        _DAY,
    )


def test_b4_b5_are_separate_and_equally_preferred_at_equal_support():
    evidence = _project(
        _cohort(4, hits=12),
        _cohort(5, hits=12, start=100, card=_SECOND),
    )
    assert evidence.for_card(_CARD).order_key == evidence.for_card(_SECOND).order_key
    assert (_rows(evidence)[4].n, _rows(evidence)[5].n) == (12, 0)
    assert (_rows(evidence, _SECOND)[4].n, _rows(evidence, _SECOND)[5].n) == (0, 12)


def test_prefer_strong_b3_evidence_over_weaker_b4_despite_the_bracket():
    evidence = _project(
        _cohort(3, hits=30),
        _cohort(4, hits=5, start=100, card=_SECOND),
    )
    assert evidence.for_card(_CARD).order_key > evidence.for_card(_SECOND).order_key > (0, 0, 0)


@pytest.mark.parametrize(
    ("n", "total", "status"),
    [
        (3, 3, "thin_sample"),
        (1, 50, "single_appearance"),
        (2, 50, "weak_support"),
    ],
)
def test_small_cohorts_and_weak_presence_show_counts_but_give_no_boost(n, total, status):
    evidence = _project(_cohort(5, total=total, hits=n))
    row = _rows(evidence)[5]
    assert (row.status, row.n, row.total, row.support_band) == (status, n, total, 0)
    assert evidence.for_card(_CARD).order_key == (0, 0, 0)


def test_unknown_missing_b5_empty_ledger_and_unlinked_card_are_not_zero():
    evidence = _project(_cohort(3))
    b3, b5, unlinked = _rows(evidence)[3], _rows(evidence)[5], _rows(evidence, _oid(24))[3]
    assert (b3.status, b3.n, b3.total) == ("not_observed", 0, 50)
    assert (b5.status, b5.n, b5.total) == ("no_verified_cohort", None, None)
    assert (unlinked.status, unlinked.n, unlinked.total) == ("unknown_card", None, None)
    assert _rows(_project(_cohort(3, total=0)))[3].total is None


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"coverage_complete": False}, "incomplete"),
        ({"card_conditioned": True}, "card_conditioned"),
        ({"snapshot_date": None}, "unverified_source"),
        ({"source_label": ""}, "unverified_source"),
    ],
)
def test_unapproved_sample_characteristics_never_supply_counts(changes, status):
    row = _rows(_project(_cohort(4, hits=30, **changes)))[4]
    assert (row.status, row.n, row.total, row.support_band) == (status, None, None, 0)


def test_same_bracket_cohorts_never_pool_or_pick_the_best_rate_per_card():
    evidence = _project(
        _cohort(4, hits=35),
        _cohort(4, hits=40, cohort_id="alternate", start=100),
    )
    row = _rows(evidence)[4]
    assert (row.status, row.n, row.total, row.support_band) == ("ambiguous_cohort", None, None, 0)


def test_dedup_canonical_board_not_row_order_printing_or_quantity_encoding():
    original = _deck(0, cards=(_CARD,), labels=(4,))
    duplicate = ranking.DeckObservation(
        _TAM,
        ((_CARD, 1), (_oid(1000), 1), (_BASIC, 1), (_BASIC, 96)),
        (4,),
    )
    rows = [original, duplicate, *(_deck(j, labels=(4,)) for j in range(1, 30))]
    b4 = _rows(_project(_cohort(4, decks=rows)))[4]
    assert (b4.n, b4.total, b4.status) == (1, 30, "single_appearance")


def test_conflicting_bracket_evidence_for_same_canonical_deck_is_excluded_everywhere():
    b4 = [_deck(j, cards=(_CARD,), labels=(4,)) for j in range(50)]
    b5 = [_deck(j, cards=(_CARD,), labels=(5,)) for j in range(50)]
    evidence = _project(_cohort(4, decks=b4), _cohort(5, decks=b5))
    observed = _rows(evidence)
    assert [(observed[b].status, observed[b].n, observed[b].total) for b in (4, 5)] == [
        ("no_eligible_decks", None, None),
        ("no_eligible_decks", None, None),
    ]


def test_unreported_or_other_source_bracket_is_not_guessed_from_cohort_label():
    trusted = [_deck(j, labels=(4,)) for j in range(1, 40)]
    extra = [_deck(40, cards=(_CARD,), labels=()), _deck(41, cards=(_CARD,), labels=(3,))]
    b4 = _rows(_project(_cohort(4, decks=trusted + extra)))[4]
    assert (b4.n, b4.total, b4.status, b4.excluded_by_bracket) == (0, 39, "not_observed", 2)


def test_ambiguous_direct_labels_do_not_soften_one_another():
    trusted = [_deck(j, labels=(4,)) for j in range(1, 40)]
    duplicate = _deck(0, cards=(_CARD,), labels=(4,))
    conflict = _deck(0, cards=(_CARD,), labels=(4, 5))
    b4 = _rows(_project(_cohort(4, decks=[*trusted, duplicate, conflict])))[4]
    assert (b4.n, b4.total) == (0, 39)


@pytest.mark.parametrize(
    "deck",
    [
        _deck(0, commander=_CHULANE),
        ranking.DeckObservation(_TAM, ((_BASIC, 98), ("not-oracle", 1)), (4,)),
        ranking.DeckObservation(_TAM, ((_BASIC, 97), (_TAM, 1), (_CARD, 1)), (4,)),
        ranking.DeckObservation(_TAM, ((_BASIC, 98), (_CARD, True)), (4,)),
        ranking.DeckObservation(_TAM, ((_BASIC, 98),), (4,)),
    ],
)
def test_incomplete_wrong_commander_and_invalid_structures_cannot_claim_exact_counts(deck):
    row = _rows(_project(_cohort(4, decks=[deck, *(_deck(j, labels=(4,)) for j in range(1, 41))])))[
        4
    ]
    assert (row.status, row.n, row.total) == ("incomplete", None, None)


@pytest.mark.parametrize("relation", ["conditional", "discussed", "mention", "listed_in_example"])
def test_unambiguous_guide_note_is_only_a_preference_if_it_is_an_explicit_recommendation(relation):
    review = _project(guides=[_guide(relation)]).for_card(_GUIDE_CARD)
    assert tuple(n.relationship for n in review.guide_notes) == (relation,)
    assert review.order_key == (0, 0, 0)


def test_guide_recommendation_preserves_attribution_without_stacking_duplicates():
    guide = _guide()
    review = _project(guides=[guide, guide, _guide(source_id="second-guide")]).for_card(_GUIDE_CARD)
    assert review.order_key == (0, 0, 1)
    assert sorted(n.source_id for n in review.guide_notes) == ["second-guide", "test-primer"]
    assert all(
        n.observed_on == _DAY and n.author and n.locator for n in review.positive_guide_notes
    )
    assert len(review.positive_guide_notes) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"oracle_id": _oid(24)},
        {"author": ""},
        {"locator": ""},
        {"observed_on": None},
    ],
)
def test_unattributable_recommendation_never_counts(changes):
    evidence = _project(guides=[_guide(**changes)]).for_card(_GUIDE_CARD)
    assert evidence.guide_notes == ()
    assert evidence.order_key == (0, 0, 0)


def test_same_source_statement_with_conflicting_classification_does_not_boost():
    notes = [_guide(), _guide("conditional")]
    review = _project(guides=notes).for_card(_GUIDE_CARD)
    assert review.order_key == (0, 0, 0)
    assert review.positive_guide_notes == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"locator": "Individual card section "},
        {"locator": "\tIndividual card section"},
        {"source_id": " test-primer\n"},
        {"source_id": "test-primer\t", "locator": "  Individual card section\t"},
    ],
)
def test_guide_citation_boundary_whitespace_cannot_hide_conflicts(changes):
    original = _guide()
    conditional = _guide("conditional", **changes)
    review = _project(guides=[original, conditional]).for_card(_GUIDE_CARD)
    assert set(review.guide_notes) == {original, conditional}
    assert review.order_key == (0, 0, 0)
    assert review.positive_guide_notes == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"locator": "Different card section"},
        {"locator": "individual card section"},
        {"locator": "Individual  card section"},
        {"source_id": "Test-primer"},
    ],
)
def test_guide_citation_identity_preserves_distinct_locators_and_source_ids(changes):
    original = _guide()
    other = _guide("conditional", **changes)
    review = _project(guides=[original, other]).for_card(_GUIDE_CARD)
    assert set(review.guide_notes) == {original, other}
    assert review.order_key == (0, 0, 1)
    assert review.positive_guide_notes == (original,)


def test_guide_citation_boundary_whitespace_keeps_matching_recommendations_positive():
    original = _guide()
    padded = _guide(source_id=" test-primer ", locator="Individual card section \t")
    review = _project(guides=[original, padded]).for_card(_GUIDE_CARD)
    assert set(review.positive_guide_notes) == {original, padded}
    assert review.order_key == _project(guides=[original]).for_card(_GUIDE_CARD).order_key
    assert review.order_key == (0, 0, 1)


def test_optional_native_order_is_tam_only_stable_and_preserves_baseline_tiers():
    evidence = _project(_cohort(3, hits=12, card=_SECOND), guides=[_guide()])
    rows = [(_CARD, "A"), (_SECOND, "B"), (_GUIDE_CARD, "A")]
    request = dict(
        oracle_id=lambda row: row[0], baseline_group=lambda row: row[1], evidence=evidence
    )
    request["commander_oracle_id"] = _TAM
    assert ranking.order_for_tam(rows, commander_name=TAM_COMMANDER_NAME, **request) == rows
    assert (
        ranking.order_for_tam(
            rows, commander_name="Chulane, Teller of Tales", enabled=True, **request
        )
        == rows
    )
    assert ranking.order_for_tam(
        rows, commander_name=TAM_COMMANDER_NAME, enabled=True, **request
    ) == [rows[2], rows[1], rows[0]]
    request["commander_oracle_id"] = _CHULANE
    assert (
        ranking.order_for_tam(rows, commander_name=TAM_COMMANDER_NAME, enabled=True, **request)
        == rows
    )
    request["commander_oracle_id"] = _TAM
    request["evidence"] = _project()
    assert (
        ranking.order_for_tam(rows, commander_name=TAM_COMMANDER_NAME, enabled=True, **request)
        == rows
    )


def test_no_additive_bonus_when_multiple_brackets_and_guide_sources_back_same_card():
    b3, b4 = _cohort(3, hits=25, card=_GUIDE_CARD), _cohort(4, hits=25, start=100, card=_GUIDE_CARD)
    guides = [_guide(), _guide(source_id="second-guide")]
    combined = _project(b3, b4, guides=guides).for_card(_GUIDE_CARD)
    strong_only = _project(b4, guides=guides[:1]).for_card(_GUIDE_CARD)
    assert combined.order_key == strong_only.order_key
    assert [(row.n, row.total) for row in combined.brackets[:2]] == [(25, 50), (25, 50)]


def test_many_reprints_do_not_rescue_a_thin_sample():
    unique = [_deck(i, cards=(_CARD,), labels=(4,)) for i in range(29)]
    b4 = _rows(_project(_cohort(4, decks=unique * 2)))[4]
    assert (b4.status, b4.n, b4.total, b4.support_band) == ("thin_sample", 29, 29, 0)
    new_list = _deck(30, cards=(_CARD,), labels=(4,))
    b4 = _rows(_project(_cohort(4, decks=[*unique, new_list])))[4]
    assert (b4.status, b4.n, b4.total) == ("supported", 30, 30)


def test_same_observed_share_is_penalized_more_in_a_smaller_cohort():
    small = _rows(_project(_cohort(3, total=30, hits=15)))[3]
    large = _rows(_project(_cohort(3, total=220, hits=110)))[3]
    assert 0 < small.support_band < large.support_band


def test_zero_occurrences_in_a_small_sample_are_still_labelled_thin():
    b4 = _rows(_project(_cohort(4, total=3, hits=0)))[4]
    assert (b4.status, b4.n, b4.total) == ("thin_sample", 0, 3)


def test_band_rule_matches_independent_wilson_calculation():
    # An independent, ordinary float form guards the integer cut inequality.
    cuts = (0.02, 0.10, 0.20, 0.35, 0.50)
    z = 1.96
    for total in [30, 31, 50, 123, 2048]:
        for n in range(2, total + 1):
            p = n / total
            lower = (
                p + z**2 / (2 * total) - z * ((p * (1 - p) + z**2 / (4 * total)) / total) ** 0.5
            ) / (1 + z**2 / total)
            assert ranking._support(n, total)[1] == sum(lower >= cut for cut in cuts)
