"""Offline regression controls for snapshot research (#2248, #2254)."""

from __future__ import annotations

import hashlib

import pytest
import scripts.analysis.usage_snapshot_2248_2254 as snapshot
from scripts.analysis.usage_snapshot_2248_2254 import (
    CHULANE_NAME,
    TAM_NAME,
    _validate_100_card_oracle_deck,
    compute_archidekt_cooccurrence,
    resolve_snapshot,
    resolve_source_identities_across_snapshot,
)


def _mock_oracle() -> tuple[dict[str, dict], dict[str, str]]:
    cards = {
        "oid-chulane": {"name": CHULANE_NAME, "type_line": "Legendary Creature", "oracle_text": ""},
        "oid-tam": {"name": TAM_NAME, "type_line": "Legendary Creature", "oracle_text": ""},
        "oid-aluren": {"name": "Aluren", "type_line": "Enchantment", "oracle_text": ""},
        "oid-drake": {
            "name": "Shrieking Drake",
            "type_line": "Creature — Drake",
            "oracle_text": "",
        },
        "oid-tatyova": {
            "name": "Tatyova, Benthic Druid",
            "type_line": "Legendary Creature",
            "oracle_text": "Landfall — Whenever a land you control enters, gain 1 life and draw.",
        },
        "oid-forest": {"name": "Forest", "type_line": "Basic Land — Forest", "oracle_text": ""},
        "oid-tower": {"name": "Command Tower", "type_line": "Land", "oracle_text": ""},
        "oid-sol": {"name": "Sol Ring", "type_line": "Artifact", "oracle_text": ""},
        "oid-syn-a": {"name": "Synergy A", "type_line": "Enchantment", "oracle_text": ""},
        "oid-syn-b": {"name": "Synergy B", "type_line": "Enchantment", "oracle_text": ""},
    }
    for i in range(25):
        cards[f"oid-c{i}"] = {
            "name": f"Elf {i}",
            "type_line": "Creature — Elf",
            "oracle_text": "Landfall — test." if i < 6 else "Tap: Add G.",
        }
    unique_name = {v["name"]: k for k, v in cards.items()}
    return cards, unique_name


def test_blocker1_unresolved_100_card_deck_is_strictly_rejected() -> None:
    """A 100-card deck with 98 unresolved cards and 2 resolved cards MUST be rejected."""
    oracle, unique_name = _mock_oracle()
    # 1 commander + 1 Command Tower + 98 unresolved unknown copies = 100 copies total
    cards = [
        {"name": TAM_NAME, "quantity": 1},
        {"name": "Command Tower", "quantity": 1},
        {"name": "Unresolved Mystery Card", "quantity": 98},
    ]
    oids, _names, err = _validate_100_card_oracle_deck(cards, TAM_NAME, unique_name, oracle)
    assert oids is None
    assert err == "rejected_unresolved_oracle"

    # Singleton violation (2 non-basic Command Towers + 97 Forests + 1 Tam = 100) also rejected
    singleton_bad = [
        {"name": TAM_NAME, "quantity": 1},
        {"name": "Command Tower", "quantity": 2},
        {"name": "Forest", "quantity": 97},
    ]
    oids_s, _, err_s = _validate_100_card_oracle_deck(singleton_bad, TAM_NAME, unique_name, oracle)
    assert oids_s is None
    assert err_s == "rejected_singleton_violation"

    # Valid 100-card deck (1 Tam + 1 Command Tower + 98 Basic Forests) passes
    valid_100 = [
        {"name": TAM_NAME, "quantity": 1},
        {"name": "Command Tower", "quantity": 1},
        {"name": "Forest", "quantity": 98},
    ]
    oids_ok, _, err_ok = _validate_100_card_oracle_deck(valid_100, TAM_NAME, unique_name, oracle)
    assert err_ok is None and oids_ok is not None and sum(oids_ok.values()) == 100


def test_cross_bracket_source_id_resolution_order_invariant_and_tz_strict() -> None:
    """Resolve source_id across ALL brackets before stratification; order-invariant; strict tz."""
    candidates = [
        # 1001: older revision in B4, newer revision in B5 -> counts ONCE, in B5 only
        {
            "source_id": "1001",
            "bracket": "B4",
            "revision_ts": "2026-11-01T10:00:00Z",
            "content_hash": "hash-1001-b4",
            "oracle_ids": {"oid-chulane", "oid-tower"},
        },
        {
            "source_id": "1001",
            "bracket": "B5",
            "revision_ts": "2026-11-10T12:00:00Z",
            "content_hash": "hash-1001-b5",
            "oracle_ids": {"oid-chulane", "oid-sol"},
        },
        # 1002: equal content & equal timestamp, DIFFERENT brackets (B4 vs B5) -> CONFLICT (excluded from both!)
        {
            "source_id": "1002",
            "bracket": "B4",
            "revision_ts": "2026-11-12T00:00:00Z",
            "content_hash": "hash-1002-same",
            "oracle_ids": {"oid-chulane", "oid-tatyova"},
        },
        {
            "source_id": "1002",
            "bracket": "B5",
            "revision_ts": "2026-11-12T00:00:00+00:00",
            "content_hash": "hash-1002-same",
            "oracle_ids": {"oid-chulane", "oid-tatyova"},
        },
        # 1003: timezone-naive timestamp on conflicting revisions -> CONFLICT (never guess UTC!)
        {
            "source_id": "1003",
            "bracket": "B4",
            "revision_ts": "2026-11-12T00:00:00",  # naive (no Z / offset)
            "content_hash": "hash-1003-a",
            "oracle_ids": {"oid-chulane", "oid-syn-a"},
        },
        {
            "source_id": "1003",
            "bracket": "B4",
            "revision_ts": "2026-11-13T00:00:00Z",
            "content_hash": "hash-1003-b",
            "oracle_ids": {"oid-chulane", "oid-syn-b"},
        },
        # 1004: archived EDHREC urlhash repeated across B3 & B4 with naive date -> CONFLICT
        {
            "source_id": "edhrec_urlhash_xyz",
            "bracket": "B3",
            "revision_ts": "2026-11-15",
            "content_hash": "hash-edh-1",
            "oracle_ids": {"oid-chulane", "oid-syn-a"},
        },
        {
            "source_id": "edhrec_urlhash_xyz",
            "bracket": "B4",
            "revision_ts": "2026-11-15",
            "content_hash": "hash-edh-1",
            "oracle_ids": {"oid-chulane", "oid-syn-a"},
        },
        # 1005: exact same (content_hash, bracket) repeated -> collapsed once in B3
        {
            "source_id": "1005",
            "bracket": "B3",
            "revision_ts": "2026-11-05T08:00:00Z",
            "content_hash": "hash-1005",
            "oracle_ids": {"oid-chulane", "oid-tatyova"},
        },
        {
            "source_id": "1005",
            "bracket": "B3",
            "revision_ts": "2026-11-06T08:00:00Z",
            "content_hash": "hash-1005",
            "oracle_ids": {"oid-chulane", "oid-tatyova"},
        },
    ]

    by_b_fwd, stats_fwd, conflicts_fwd = resolve_source_identities_across_snapshot(candidates)
    by_b_rev, stats_rev, conflicts_rev = resolve_source_identities_across_snapshot(
        list(reversed(candidates))
    )

    # 100% invariant to input order
    assert stats_fwd == stats_rev
    assert conflicts_fwd == conflicts_rev
    assert {b: [d["source_id"] for d in ds] for b, ds in by_b_fwd.items()} == {
        b: [d["source_id"] for d in ds] for b, ds in by_b_rev.items()
    }

    # 1001 appears ONLY in B5 (latest revision), NEVER in B4
    assert [d["source_id"] for d in by_b_fwd["B5"]] == ["1001"]
    assert by_b_fwd["B5"][0]["content_hash"] == "hash-1001-b5"
    assert [d["source_id"] for d in by_b_fwd["B4"]] == []
    assert [d["source_id"] for d in by_b_fwd["B3"]] == ["1005"]

    # 1002, 1003, and edhrec_urlhash_xyz all reported as unresolvable conflicts
    assert stats_fwd["superseded_revisions_removed"] == 1
    assert stats_fwd["duplicate_same_source_id_identical_state"] == 1
    assert stats_fwd["unresolvable_source_id_conflicts"] == 3
    reasons = {c["source_id"]: c["reason"] for c in conflicts_fwd}
    assert reasons == {
        "1002": "tied_latest_timestamp_conflicting_state",
        "1003": "missing_or_ambiguous_timezone_timestamp",
        "edhrec_urlhash_xyz": "missing_or_ambiguous_timezone_timestamp",
    }


def test_cooccurrence_all_suppressed_degenerate_2x2_weak_ab_and_valid_positive() -> None:
    """Suppress degenerate 2x2, AB<2 weak support (N=20,A=5,B=4,AB=1), and keep valid positive."""
    oracle, _ = _mock_oracle()

    # Case 1: N=20, A=5, B=4, AB=1 -> expected_ab = 1.0, but AB=1 < 2 -> MUST be suppressed!
    weak_ab_decks = []
    for i in range(20):
        oids = {"oid-chulane", "oid-tower"}  # oid-tower in 20/20 (degenerate constant marginal)
        if i < 5:
            oids.add("oid-syn-a")  # A=5
        if i == 0 or (10 <= i <= 12):
            oids.add("oid-syn-b")  # B=4, AB=1 (only i==0 overlaps!)
        weak_ab_decks.append(
            {
                "source": "chulane_archidekt",
                "bracket": "B4",
                "plan_status": "verified",
                "oracle_ids": oids,
            }
        )
    res_weak = _synthetic_lift(weak_ab_decks, "oid-chulane", oracle, top_k=10)
    assert res_weak["N"] == 20
    assert res_weak["lift_computable"] is False
    assert res_weak["evaluable_lift_pairs"] == 0
    by_pair = {frozenset((p["card_a"], p["card_b"])): p for p in res_weak["pairs"]}
    ab1_pair = by_pair[frozenset(("Synergy A", "Synergy B"))]
    assert (ab1_pair["A"], ab1_pair["B"], ab1_pair["AB"]) == (5, 4, 1)
    assert ab1_pair["lift"] is None
    assert ab1_pair["lift_suppressed_reason"] == "weak_support_AB_lt_2"
    assert (
        by_pair[frozenset(("Command Tower", "Synergy A"))]["lift_suppressed_reason"]
        == "degenerate_2x2_constant_marginal"
    )

    # Case 2: Valid positive (N=20, A=5, B=5, AB=5 -> lift=4.0) alongside degenerate Command Tower
    mixed_decks = []
    for i in range(20):
        oids = {"oid-chulane", "oid-tower"}
        if i < 5:
            oids.add("oid-syn-a")
            oids.add("oid-syn-b")
        mixed_decks.append(
            {
                "source": "chulane_archidekt",
                "bracket": "B4",
                "plan_status": "verified",
                "oracle_ids": oids,
            }
        )
    res_pos = _synthetic_lift(mixed_decks, "oid-chulane", oracle, top_k=10)
    assert res_pos["N"] == 20
    assert res_pos["lift_computable"] is True
    assert res_pos["evaluable_lift_pairs"] == 1
    assert res_pos["suppressed_pairs"] == 2
    assert res_pos["pairs"][0]["lift"] == 4.0
    assert {res_pos["pairs"][0]["card_a"], res_pos["pairs"][0]["card_b"]} == {
        "Synergy A",
        "Synergy B",
    }


@pytest.mark.parametrize("source", ["tam_archidekt", "chulane_archidekt", "chulane_edhrec_corpus"])
@pytest.mark.parametrize(
    "failure",
    [
        "invalid",
        "out_of_scope",
        "missing_date",
        "overflow",
        "naive",
        "tags",
        "new_valid",
        "older_invalid",
    ],
)
def test_observation_quarantine_before_filter(source, failure):
    oracle, lookup = _mock_oracle()
    tam = source == "tam_archidekt"
    commander = TAM_NAME if tam else CHULANE_NAME

    def observation(br, ts):
        return {
            "id": 123,
            "urlhash": "u",
            "bracket_reported": br,
            "bracket": br,
            "updated_at": ts,
            "savedate": ts,
            "created_at": "2020-01-01T00:00:00Z",
            "valid": True,
            "_deleted_entries": False,
            "_name_missing": False,
            "commander_category_cards": [commander],
            "commanders": [commander],
            "tags": ["Ramp"],
            "cards": [
                {"name": commander, "quantity": 1, "categories": ["Commander"], "companion": False},
                {"name": "Forest", "quantity": 99, "categories": ["Land"], "companion": False},
            ],
        }

    old = observation(4, "2026-01-01T00:00:00Z")
    new = observation(5, "2026-01-02T00:00:00Z")
    if failure == "tags":
        new = observation(4, "2026-01-01T01:00:00+01:00")
        new["tags"] = ["Combo"]
    elif failure == "invalid":
        new["cards"] = []
    elif failure == "older_invalid":
        old["cards"] = []
    elif failure == "out_of_scope":
        new = observation(2, "2026-01-02T00:00:00Z")
    elif failure in {"missing_date", "overflow", "naive"}:
        new = observation(
            5,
            {
                "missing_date": None,
                "overflow": "0001-01-01T00:00:00+14:00",
                "naive": "2026-01-02T00:00:00",
            }[failure],
        )
    rows = [(None if tam else f"B{d['bracket']}", d) for d in (old, new)]
    result = resolve_snapshot(source, rows, lookup, oracle)
    assert result == resolve_snapshot(source, rows[::-1], lookup, oracle)
    by_b, _, conflicts = result
    assert not by_b["B3"] and not by_b["B4"]
    if failure in {"new_valid", "older_invalid"}:
        assert len(by_b["B5"]) == 1 and not conflicts
        assert by_b["B5"][0]["plan_status"] == "unknown"
    else:
        assert not by_b["B5"] and len(conflicts) == 1
        if failure == "tags":
            assert conflicts[0]["reason"] == "tied_latest_timestamp_conflicting_state"


def test_reject_mixed_cohorts_and_weakening():
    for field in ("source", "bracket"):
        with pytest.raises(ValueError, match="pool"):
            compute_archidekt_cooccurrence([{field: "a"}, {field: "b"}], "c", {})
    with pytest.raises(ValueError, match="relax"):
        compute_archidekt_cooccurrence([], "c", {}, min_lift_ab=1)


def test_unknown_snapshot_cannot_enter_plan_lift():
    with pytest.raises(ValueError, match="verified"):
        compute_archidekt_cooccurrence(
            [
                {
                    "source": "tam_archidekt",
                    "bracket": "B4",
                    "plan_status": "unknown",
                    "oracle_ids": {"a"},
                }
            ],
            "c",
            {},
        )


def test_two_hits_at_minimum_expected_support_and_no_clone_inflation():
    oracle, _ = _mock_oracle()
    decks = []
    for i in range(20):
        oids = ["oid-chulane"]
        if i < 5:
            oids.extend(["oid-syn-a", "oid-syn-a"])
        if i in (0, 1, 7, 8):
            oids.append("oid-syn-b")
        decks.append(
            {
                "source": "chulane_archidekt",
                "bracket": "B4",
                "plan_status": "verified",
                "oracle_ids": oids,
            }
        )
    pair = _synthetic_lift(decks, "oid-chulane", oracle)["pairs"][0]
    assert (pair["N"], pair["A"], pair["B"], pair["AB"], pair["lift"]) == (20, 5, 4, 2, 2.0)


def _synthetic_rows(decks, oracle):
    """Synthetic arithmetic controls only; no real source identity or attestation."""
    for i, deck in enumerate(decks):
        extra = f"test-basic-{i}"
        oracle[extra] = {"name": extra, "type_line": "Basic Land"}
        counts = dict.fromkeys(set(deck["oracle_ids"]), 1)
        counts[extra] = 100 - len(counts)
        deck.update(
            source_id=str(i + 1),
            commander_oid="oid-chulane",
            plan="ramp_landfall_card_advantage_non_combo",
            snapshot_sha256="b" * 64,
            oracle_snapshot_sha256="e" * 64,
            evidence_sha256=hashlib.sha256(f"fixture-{i}".encode()).hexdigest(),
            oid_counts=counts,
            oracle_ids=set(counts),
            content_hash=hashlib.sha256(str(tuple(sorted(counts.items()))).encode()).hexdigest(),
        )
    for oid, card in oracle.items():
        card.update(
            oracle_id=oid,
            layout="normal",
            color_identity=["W", "U", "G"] if oid == "oid-chulane" else [],
            legalities={"commander": "legal"},
            games=["paper"],
        )
    return decks


def _synthetic_lift(decks, cmd, oracle, **kwargs):
    rows = _synthetic_rows(decks, oracle)
    digest = snapshot._cohort_digest(rows, cmd, oracle)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(snapshot, "_REVIEWED_COHORTS", frozenset({digest}))
        return compute_archidekt_cooccurrence(rows, cmd, oracle, **kwargs)


def _small_fixture():
    oracle, _ = _mock_oracle()
    rows = _synthetic_rows(
        [
            {
                "source": "chulane_archidekt",
                "bracket": "B4",
                "plan_status": "verified",
                "oracle_ids": {"oid-chulane", "oid-tower"},
            }
            for _ in range(4)
        ],
        oracle,
    )
    return rows, oracle


def test_caller_verified_or_self_hashed_rows_are_not_authority():
    rows, oracle = _small_fixture()
    with pytest.raises(ValueError, match="independent"):
        compute_archidekt_cooccurrence(rows, "oid-chulane", oracle)
    with pytest.raises(ValueError, match="duplicate"):
        compute_archidekt_cooccurrence(rows * 5, "oid-chulane", oracle)
    with pytest.raises(ValueError):
        compute_archidekt_cooccurrence(
            [
                {
                    "source": "chulane_archidekt",
                    "bracket": "B4",
                    "plan_status": "verified",
                    "oracle_ids": {"oid-chulane"},
                }
            ],
            "oid-chulane",
            oracle,
        )


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("snapshot_sha256", "e" * 64),
        ("plan", "other"),
        ("commander_oid", "oid-tam"),
        ("source", "tam_archidekt"),
        ("bracket", "B3"),
        ("source_id", " 0001 "),
        ("source_id", 1),
        ("evidence_sha256", None),
        ("content_hash", "0" * 64),
        ("oracle_ids", {"oid-chulane"}),
        ("plan_status", "unknown"),
    ],
)
def test_bad_provenance_never_pools(field, bad):
    rows, oracle = _small_fixture()
    rows[1][field] = bad
    with pytest.raises(ValueError):
        snapshot._cohort_digest(rows, "oid-chulane", oracle)


def test_cohort_binding_rejects_subset_swapped_evidence_and_clone(monkeypatch):
    rows, oracle = _small_fixture()
    cmd = "oid-chulane"
    digest = snapshot._cohort_digest(rows, cmd, oracle)
    monkeypatch.setattr(snapshot, "_REVIEWED_COHORTS", frozenset({digest}))
    assert compute_archidekt_cooccurrence(rows[::-1], cmd, oracle)["N"] == 4
    with pytest.raises(ValueError, match="independent"):
        compute_archidekt_cooccurrence(rows[:-1], cmd, oracle)
    rows[1]["evidence_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="independent"):
        compute_archidekt_cooccurrence(rows, cmd, oracle)
    rows[1] = dict(rows[0], source_id="2", evidence_sha256="c" * 64)
    with pytest.raises(ValueError, match="cloned"):
        compute_archidekt_cooccurrence(rows, cmd, oracle)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("type_line", "Basic Land"),
        ("type_line", None),
        ("oracle_id", "other"),
        ("name", "Altered"),
        ("color_identity", ["R"]),
        ("color_identity", ["U"]),
        ("legalities", {"commander": "banned"}),
        ("games", ["mtgo"]),
        ("layout", "token"),
    ],
)
def test_oracle_mutation_cannot_reuse_manifest(field, bad, monkeypatch):
    rows, oracle = _small_fixture()
    cmd = "oid-chulane"
    digest = snapshot._cohort_digest(rows, cmd, oracle)
    monkeypatch.setattr(snapshot, "_REVIEWED_COHORTS", frozenset({digest}))
    assert compute_archidekt_cooccurrence(rows, cmd, dict(reversed(oracle.items())))["N"] == 4
    oracle["oid-tower"][field] = bad
    with pytest.raises(ValueError):
        compute_archidekt_cooccurrence(rows, cmd, oracle)


def test_different_raw_oracle_pin_cannot_reuse_manifest(monkeypatch):
    rows, oracle = _small_fixture()
    cmd = "oid-chulane"
    digest = snapshot._cohort_digest(rows, cmd, oracle)
    monkeypatch.setattr(snapshot, "_REVIEWED_COHORTS", frozenset({digest}))
    for row in rows:
        row["oracle_snapshot_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="independent"):
        compute_archidekt_cooccurrence(rows, cmd, oracle)
    rows[0]["oracle_snapshot_sha256"] = "e" * 64
    with pytest.raises(ValueError, match="pool"):
        compute_archidekt_cooccurrence(rows, cmd, oracle)
