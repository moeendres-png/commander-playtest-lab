"""Regression tests and negative controls for usage_gaps_2248_2254.py (Refs #2248, #2254, #2405)."""

from __future__ import annotations

import math
from collections import Counter

import pytest
from scripts.analysis.usage_gaps_2248_2254 import (
    CHULANE_NAME,
    MEASURED_DECKTYPE_BROAD,
    TAM_NAME,
    _apply_verified_decision_ledger,
    _screen_chulane_heuristic_non_combo,
    _validate_100_card_oracle_deck,
    compute_archidekt_cooccurrence,
    resolve_source_identities_across_snapshot,
    screen_chulane_heuristic_hints,
    screen_tam_heuristic_hints,
    validate_gap_record,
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


def _base_valid_record() -> dict:
    return {
        "quelle": "edhrec",
        "commander": TAM_NAME,
        "decktyp_angefragt": "planeswalker_superfriends",
        "decktyp_gemessen": MEASURED_DECKTYPE_BROAD,
        "bracket": "B4",
        "oracle_id": "oid-tower",
        "metrik": "edhrec_inclusion",
        "einheit": "decks",
        "n": 10,
        "N": 20,
        "status": "belegt",
    }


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


def test_blocker2_and_3_fail_closed_duplicates_bounds_units_nan_and_decktype_key() -> None:
    """Reject duplicate keys, n > N, invalid units, NaN/Inf, and non-null on fehlt/gesperrt."""
    seen: set[tuple[str, ...]] = set()
    rec = _base_valid_record()
    pk1 = validate_gap_record(rec, seen)
    assert MEASURED_DECKTYPE_BROAD in pk1

    # Duplicate key fails closed
    with pytest.raises(ValueError, match="Duplicate output key"):
        validate_gap_record(dict(rec), seen)

    # Distinct decktyp_gemessen is a distinct key (requested vs measured separated)
    rec_archetype = dict(
        rec, decktyp_gemessen="planeswalker_superfriends", status="gesperrt", n=None, N=None
    )
    pk2 = validate_gap_record(rec_archetype, seen)
    assert pk2 != pk1

    # n > N rejected
    with pytest.raises(ValueError, match="0 <= n <= N"):
        validate_gap_record(dict(rec, oracle_id="oid-2", n=25, N=20), seen)

    # Invalid unit rejected
    with pytest.raises(ValueError, match="Invalid unit"):
        validate_gap_record(dict(rec, oracle_id="oid-3", einheit="percent"), seen)

    # NaN and Infinity rejected
    with pytest.raises(ValueError, match="Non-finite"):
        validate_gap_record(
            dict(rec, oracle_id="oid-4", metrik="edhrec_lift", einheit="lift_ratio", n=math.nan),
            seen,
        )
    with pytest.raises(ValueError, match="Non-finite"):
        validate_gap_record(
            dict(rec, oracle_id="oid-5", metrik="edhrec_lift", einheit="lift_ratio", n=math.inf),
            seen,
        )

    # Missing/blocked status with non-null n or N rejected
    with pytest.raises(ValueError, match="must have n=None and N=None"):
        validate_gap_record(dict(rec, oracle_id="oid-6", status="fehlt", n=0, N=20), seen)


def test_blocker5_cooccurrence_lift_vs_ab_and_thin_sample_suppression() -> None:
    """Thin samples suppress lift; valid samples report base rates and rank true lift above raw AB."""
    oracle, _ = _mock_oracle()

    # Thin sample (N=3 < 20): lift MUST be suppressed (None)
    thin_decks = [
        {"oracle_ids": {"oid-chulane", "oid-tower", "oid-sol", "oid-forest"}},
        {"oracle_ids": {"oid-chulane", "oid-tower", "oid-sol", "oid-forest"}},
        {"oracle_ids": {"oid-chulane", "oid-tower", "oid-forest"}},
    ]
    thin = compute_archidekt_cooccurrence(thin_decks, "oid-chulane", oracle, top_k=10)
    assert thin["N"] == 3 and thin["lift_computable"] is False
    assert all(p["lift"] is None and p["lift_suppressed_reason"] for p in thin["pairs"])
    assert all("Forest" not in (p["card_a"], p["card_b"]) for p in thin["pairs"])

    # Sufficient sample (N=20): staples (Command Tower + Sol Ring) appear in 19/20 independently
    # (AB=18 -> lift ~ 0.997), while Synergy A + Synergy B appear together in exactly 5/20 (lift = 4.0)
    decks_20 = []
    for i in range(20):
        oids = {"oid-chulane", "oid-forest"}
        if i < 19:
            oids.add("oid-tower")
        if i >= 1:
            oids.add("oid-sol")
        if i < 5:
            oids.add("oid-syn-a")
            oids.add("oid-syn-b")
        decks_20.append({"oracle_ids": oids})
    res = compute_archidekt_cooccurrence(decks_20, "oid-chulane", oracle, top_k=10)
    assert res["N"] == 20 and res["lift_computable"] is True
    top = res["pairs"][0]
    assert {top["card_a"], top["card_b"]} == {"Synergy A", "Synergy B"}
    assert top["AB"] == 5 and top["lift"] == 4.0 and top["base_rate_ab"] == 0.0625


def test_chulane_heuristic_non_combo_screen_excludes_title_and_bounce_shell() -> None:
    oracle, _ = _mock_oracle()
    base_oids = Counter({f"oid-c{i}": 1 for i in range(24)})
    base_oids["oid-chulane"] = 1
    base_names = {oracle[k]["name"] for k in base_oids}

    ok, reason = _screen_chulane_heuristic_non_combo(
        {"name": "Chulane Landfall Value", "tags": ["Landfall"]}, base_oids, base_names, oracle
    )
    assert ok is True and reason == "heuristic_screen_passed"

    ok_t, reason_t = _screen_chulane_heuristic_non_combo(
        {"name": "Chulane Infinite Combo", "tags": ["Combo"]}, base_oids, base_names, oracle
    )
    assert ok_t is False and reason_t == "excluded_combo_title_or_tag"

    combo_oids = Counter(base_oids)
    combo_oids["oid-aluren"] = 1
    combo_oids["oid-drake"] = 1
    ok_s, reason_s = _screen_chulane_heuristic_non_combo(
        {"name": "Chulane Value", "tags": []},
        combo_oids,
        base_names | {"Aluren", "Shrieking Drake"},
        oracle,
    )
    assert ok_s is False and reason_s == "excluded_infinite_bounce_shell"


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
        weak_ab_decks.append({"oracle_ids": oids})
    res_weak = compute_archidekt_cooccurrence(weak_ab_decks, "oid-chulane", oracle, top_k=10)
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
        mixed_decks.append({"oracle_ids": oids})
    res_pos = compute_archidekt_cooccurrence(mixed_decks, "oid-chulane", oracle, top_k=10)
    assert res_pos["N"] == 20
    assert res_pos["lift_computable"] is True
    assert res_pos["evaluable_lift_pairs"] == 1
    assert res_pos["suppressed_pairs"] == 2
    assert res_pos["pairs"][0]["lift"] == 4.0
    assert {res_pos["pairs"][0]["card_a"], res_pos["pairs"][0]["card_b"]} == {
        "Synergy A",
        "Synergy B",
    }


def test_heuristic_hints_no_single_card_auto_exclusion_and_ledger_fail_closed() -> None:
    """Single Intruder Alarm/Aluren/Earthcraft never auto-excludes; zero hints never certifies non-combo."""
    oracle: dict[str, dict] = {
        "oid-chulane": {"name": CHULANE_NAME, "type_line": "Legendary Creature", "oracle_text": ""},
        "oid-tam": {"name": TAM_NAME, "type_line": "Legendary Creature", "oracle_text": ""},
        "oid-ia": {"name": "Intruder Alarm", "type_line": "Enchantment", "oracle_text": ""},
        "oid-aluren": {"name": "Aluren", "type_line": "Enchantment", "oracle_text": ""},
        "oid-earth": {"name": "Earthcraft", "type_line": "Enchantment", "oracle_text": ""},
        "oid-tw": {
            "name": "Time Warp",
            "type_line": "Sorcery",
            "oracle_text": "Target player takes an extra turn after this one.",
        },
        "oid-ewit": {
            "name": "Eternal Witness",
            "type_line": "Creature — Human Shaman",
            "oracle_text": "When Eternal Witness enters, return target card from your graveyard to your hand.",
        },
    }
    for i in range(10):
        oracle[f"oid-lf-{i}"] = {
            "name": f"Landfaller {i}",
            "type_line": "Creature — Druid",
            "oracle_text": "Landfall — Whenever a land you control enters, draw a card. {T}: Add {G}.",
        }

    base_shell = Counter({"oid-chulane": 1, **{f"oid-lf-{i}": 1 for i in range(10)}})

    # Single Intruder Alarm, Aluren, or Earthcraft WITHOUT partner -> NOT auto-excluded, review hint only
    for oid, card_name in (
        ("oid-ia", "Intruder Alarm"),
        ("oid-aluren", "Aluren"),
        ("oid-earth", "Earthcraft"),
    ):
        deck = Counter(base_shell)
        deck[oid] = 1
        hints = screen_chulane_heuristic_hints(deck, oracle)
        assert hints["auto_excluded"] is False
        assert hints["automatic_certification"] is False
        assert hints["combo_line_hints"] == []
        assert f"single_engine_card_needs_context:{card_name}" in hints["review_hints"]

    # Unlisted repeatable extra-turn package (Time Warp + Eternal Witness) -> zero combo_line_hints
    # AND automatic_certification is False (proving zero hints NEVER certifies combo-freedom!)
    et_deck = Counter(base_shell)
    et_deck.update({"oid-tw": 1, "oid-ewit": 1})
    et_hints = screen_chulane_heuristic_hints(et_deck, oracle)
    assert et_hints["combo_line_hints"] == []
    assert et_hints["automatic_certification"] is False

    # TAM heuristic hints also never auto-certify
    tam_hints = screen_tam_heuristic_hints(Counter({"oid-tam": 1}), oracle)
    assert tam_hints["automatic_certification"] is False

    # Verified decision ledger fails closed to 'unklar' when missing or hash-mismatched
    entry = {"source_id": "13527194", "content_hash": "hash-v1"}
    ledger = {
        ("chulane_archidekt", "B4", "13527194", "hash-v1"): {
            "decision": "bestätigt",
            "evidence_summary": "lf=19, rmp=10, drw=11",
            "rationale": "Verified non-combo Landfall/CA",
        }
    }
    cls_ok, _, _ = _apply_verified_decision_ledger(
        "chulane_archidekt", "B4", entry, ledger, et_hints
    )
    assert cls_ok == "bestätigt"
    cls_drift, _, _ = _apply_verified_decision_ledger(
        "chulane_archidekt",
        "B4",
        {"source_id": "13527194", "content_hash": "hash-v2"},
        ledger,
        et_hints,
    )
    assert cls_drift == "unklar"


def test_committed_decision_ledger_passes_plan_ledger_audit() -> None:
    """Committed deck_plan_decisions_2248_2254.json must pass plan_ledger_audit_2248."""
    import json as json_mod
    import subprocess
    import sys
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    ledger_path = repo / "data/research/deck_plan_decisions_2248_2254.json"
    audit_script = repo / "scripts/analysis/plan_ledger_audit_2248.py"
    proc = subprocess.run(
        [sys.executable, str(audit_script)],
        input=ledger_path.read_text(encoding="utf-8"),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"plan_ledger_audit_2248 failed: {proc.stdout} {proc.stderr}"
    report = json_mod.loads(proc.stdout)
    assert report["rows"] == 245
    assert report["findings"] == []
