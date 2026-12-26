"""Pure shortlist scope and independent marker contract, no app/storage."""

from dataclasses import replace

import pytest

from commander_lab.studio.tam_shortlist import (
    ShortlistChange,
    ShortlistKey,
    ShortlistRefused,
    VariantAuthority,
    VariantView,
    plan_change,
)

PARENT = "00000000-0000-4000-8000-000000000001"
PRINT_OR_FACE = "00000000-0000-4000-8000-000000000002"
OLD = "2026-12-10T18:43:20.567220Z"
NEW = "2026-12-10T18:43:20.567221Z"
CURRENT = VariantView("app-owned-deck", "Feen/Prüfung", "app-owned-deck@current", OLD)
AUTHORITY = VariantAuthority(CURRENT, CURRENT.deck_id, CURRENT.revision_id)


def _change(**overrides) -> ShortlistChange:
    options = {
        "expected": CURRENT,
        "authority": AUTHORITY,
        "oracle_id": PARENT,
        "confirmed_parent_oracle_id": PARENT,
        "marker": "test",
        "enabled": True,
    }
    options.update(overrides)
    return plan_change(**options)


def _assert_refused(code, **args):
    with pytest.raises(ShortlistRefused, match=f"^{code}$") as error:
        _change(**args)
    assert error.value.code == code
    assert PARENT not in str(error.value)
    assert CURRENT.deck_id not in str(error.value)


def test_two_finder_faces_target_one_parent_only():
    front = {"oracle_id": PARENT, "face": "Fixture front"}
    back = {"oracle_id": PARENT, "face": "Fixture back"}
    first = _change(oracle_id=front["oracle_id"])
    second = _change(oracle_id=back["oracle_id"])
    assert first == second
    assert first.key == ShortlistKey(CURRENT.deck_id, CURRENT.branch, PARENT)
    _assert_refused("card_unavailable", oracle_id=PRINT_OR_FACE)
    _assert_refused("card_unavailable", confirmed_parent_oracle_id=PRINT_OR_FACE)


def test_new_revision_or_draft_does_not_change_storage_identity():
    next_view = replace(CURRENT, revision_id="app-owned-deck@next", draft_stamp=NEW)
    next_authority = VariantAuthority(next_view, next_view.deck_id, next_view.revision_id)
    _assert_refused("stale_variant", authority=next_authority)
    assert _change(expected=next_view, authority=next_authority).key == _change().key


@pytest.mark.parametrize("changed", ["head", "new-draft", "dropped-draft"])
def test_stale_revision_and_draft_generations_refuse_before_change(changed):
    head = replace(CURRENT, revision_id="app-owned-deck@new") if changed == "head" else CURRENT
    if changed == "new-draft":
        head = replace(CURRENT, draft_stamp=NEW)
    elif changed == "dropped-draft":
        head = replace(CURRENT, draft_stamp="")
    _assert_refused(
        "stale_variant",
        authority=VariantAuthority(
            head, head.deck_id, head.revision_id if head.draft_stamp else None
        ),
    )


def test_confirmed_saved_only_tam_variant_is_allowed_with_explicit_no_draft():
    view = replace(CURRENT, draft_stamp="")
    assert (
        _change(expected=view, authority=VariantAuthority(view, view.deck_id, None)).key
        == _change().key
    )


@pytest.mark.parametrize(
    "mismatch",
    [
        "other_deck",
        "other_branch",
        "case_diff",
        "foreign_head",
        "foreign_draft",
        "draft_missing_base",
        "unconfirmed",
        "malformed",
        "raw-authority",
    ],
)
def test_foreign_unconfirmed_and_wrong_relational_scope_is_unavailable(mismatch):
    if mismatch == "other_deck":
        authority = replace(
            AUTHORITY, view=replace(CURRENT, deck_id="other"), revision_deck_id="other"
        )
    elif mismatch == "other_branch":
        authority = replace(AUTHORITY, view=replace(CURRENT, branch="other"))
    elif mismatch == "case_diff":
        authority = replace(AUTHORITY, view=replace(CURRENT, branch=CURRENT.branch.lower()))
    elif mismatch == "foreign_head":
        authority = replace(AUTHORITY, revision_deck_id="foreign")
    elif mismatch == "foreign_draft":
        authority = replace(AUTHORITY, draft_base_revision_id="elsewhere")
    elif mismatch == "draft_missing_base":
        authority = replace(AUTHORITY, draft_base_revision_id=None)
    elif mismatch == "malformed":
        authority = replace(AUTHORITY, view=replace(CURRENT, draft_stamp="junk"))
    elif mismatch == "raw-authority":
        authority = {"view": CURRENT, "revision_deck_id": CURRENT.deck_id}
    else:
        authority = None
    _assert_refused("variant_unavailable", authority=authority)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("deck_id", ""),
        ("deck_id", "x" * 201),
        ("branch", "x" * 121),
        ("branch", " \t "),
        ("branch", "x\0y"),
        ("branch", "\ud800"),
        ("revision_id", ""),
        ("draft_stamp", None),
        ("draft_stamp", "2026-02-31T16:30:40Z"),
        ("draft_stamp", "2026-12-10T16:30:40+01:00"),
    ],
)
def test_invalid_scope_is_never_normalized_to_a_valid_one(field, value):
    _assert_refused("invalid_scope", expected=replace(CURRENT, **{field: value}))


@pytest.mark.parametrize(
    "oracle",
    [
        None,
        42,
        [PARENT],
        f"scryfall:{PARENT}",
        "Walker Name",
        " " + PARENT,
        PARENT[:-1],
        "A" + PARENT[1:],
    ],
)
def test_raw_card_name_print_alias_or_noncanonical_identity_is_invalid(oracle):
    _assert_refused("invalid_card", oracle_id=oracle)


@pytest.mark.parametrize(
    "choice", ["buy", "interested", "TEST", " consider_buying", "", 0, True, []]
)
def test_no_extra_marker_or_coercion(choice):
    _assert_refused("invalid_marker", marker=choice)


@pytest.mark.parametrize("choice", ["false", "", 0, 1, None, {}])
def test_set_requires_explicit_boolean(choice):
    _assert_refused("invalid_marker_value", enabled=choice)
