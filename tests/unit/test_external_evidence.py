"""Deck Fit Score research prototype: test matrix T01-T38 (ChatGPT design)."""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts" / "analysis"))
from external_evidence import (
    Signal,
    atomic_replace,
    combine,
    guide_raw,
    playgroup_raw,
    round5_half_up,
    usage_raw,
    validate_context_rows,
    verify_sha256,
)


def sig(fam, payload, fam_id=None, q=1.0, src="s", **kw):
    kw.setdefault("evidence_kind", {"U": "inclusion", "P": "matched_winrate", "Q": "guide"}[fam])
    return Signal(fam, src, fam_id or fam, "lin-" + fam, q, payload, **kw)


def votes(n, sign=1):
    return {f"guide-{i}": sign for i in range(n)}


def u_strong(src="edhrec", **kw):
    return sig("U", dict(n_with=700, n_decks=769, p_role=0.2), src=src, **kw)


def p_strong(sign=1, src="pg", **kw):
    kw.setdefault("evidence_kind", "matched_winrate")
    kw.setdefault("pilot_concentration", 0.05)
    return sig(
        "P",
        dict(
            ci_low_pp=(30 if sign > 0 else -40),
            ci_high_pp=(40 if sign > 0 else -30),
            n_cast=100000,
            n_library=100000,
        ),
        src=src,
        **kw,
    )


def test_t01_import_count():
    rows = [{"deck": "tam", "oracle_id": f"t{i}"} for i in range(1649)] + [
        {"deck": "chulane", "oracle_id": f"c{i}"} for i in range(6329)
    ]
    assert validate_context_rows(rows, expected=7978)["rows"] == 7978


def test_t02_identity_overlap():
    rows = (
        [{"deck": "tam", "oracle_id": f"id{i}"} for i in range(1649)]
        + [{"deck": "chulane", "oracle_id": f"id{i}"} for i in range(815)]
        + [{"deck": "chulane", "oracle_id": f"x{i}"} for i in range(6329 - 815)]
    )
    r = validate_context_rows(rows)
    assert r["unique_ids"] == 7163 and r["overlap"] == 815


def test_t03_half_up_rounding():
    assert round5_half_up(62.5) == 65 and round5_half_up(57.5) == 60
    assert round5_half_up(62.4) == 60


def test_t04_wave_report_parity():
    wave = [{"deck": "tam", "oracle_id": str(i), "H": 50} for i in range(7978)]
    report = [dict(r) for r in wave]
    assert validate_context_rows(wave, expected=7978)["rows"] == 7978
    assert all(a == b for a, b in zip(wave, report, strict=True))
    report[0]["H"] = 55
    assert not all(a == b for a, b in zip(wave, report, strict=True))


def test_t05_hash_mismatch_rejected():
    assert verify_sha256(b"abc", hashlib.sha256(b"abc").hexdigest())
    assert not verify_sha256(b"abd", hashlib.sha256(b"abc").hexdigest())


def test_t06_duplicate_oracle_key():
    try:
        validate_context_rows([{"deck": "tam", "oracle_id": "a"}] * 2)
        raise AssertionError("duplicate accepted")
    except ValueError:
        pass


def test_t07_all_missing_blind_only():
    r = combine(55, [])
    assert r["status"] == "BLIND_ONLY" and r["delta"] == 0 and r["G"] == 55
    assert r["missing_families"] == ["U", "P", "Q"]


def test_t08_neutral_vs_missing():
    r = combine(55, [sig("Q", dict(votes={"a": 1, "b": -1}))])
    assert r["status"] == "OK" and r["delta"] == 0
    assert r["components"]["Q:s"]["raw"] == 0.0  # measured neutral, not null


def test_t09_extreme_positive_cap():
    r = combine(50, [u_strong(), p_strong(), sig("Q", dict(votes=votes(50)))])
    assert r["delta"] <= 4.0


def test_t10_extreme_negative_cap():
    r = combine(50, [p_strong(-1), sig("Q", dict(votes=votes(50, -1)))])
    assert r["delta"] >= -4.0


def test_t11_blind_gap_10_not_reversed():
    a = combine(80, [p_strong(-1), sig("Q", dict(votes=votes(50, -1)))])
    b = combine(70, [u_strong(), p_strong(), sig("Q", dict(votes=votes(50)))])
    assert a["G"] > b["G"]


def test_t12_clamp_100():
    assert combine(99, [p_strong()])["G"] == 100


def test_t13_clamp_0():
    assert combine(1, [p_strong(-1)])["G"] == 0


def test_t14_b5_small_n_no_b3_contribution():
    r = combine(50, [u_strong(cohort="B5")])
    assert r["delta"] == 0
    assert r["components"]["U:edhrec"]["status"] == "CONTEXT_MISMATCH"


def test_t15_no_cohort_pooling():
    for cohort in ("B2", "B4", "B5"):
        assert combine(50, [u_strong(cohort=cohort)])["delta"] == 0


def test_t16_aggregate_not_double_counted():
    a = u_strong(src="edhrec-b3")
    b = sig(
        "U", dict(n_with=700, n_decks=9094, p_role=0.2), fam_id="U", src="edhrec-aggregate", q=0.5
    )
    r = combine(50, [a, b])
    assert r["dropped_duplicate_sources"] == ["edhrec-aggregate"]


def test_t17_same_lineage_once():
    a = u_strong(src="edhrec")
    b = Signal(
        "U", "archidekt", "other-family", "lin-U", 0.5, dict(n_with=700, n_decks=769, p_role=0.2)
    )
    r = combine(50, [a, b])
    assert r["dropped_duplicate_sources"] == ["archidekt"]
    assert r["delta"] == 1.5  # U weight only, no renormalization


def test_t18_snapshot_lineage_once():
    a = p_strong(src="atlas-new")
    b = p_strong(src="atlas-old", q=0.5)
    assert combine(50, [a, b])["dropped_duplicate_sources"] == ["atlas-old"]


def test_t19_playgroup_no_bracket_context_cap():
    r = combine(50, [p_strong(context_factor=0.25)])
    assert r["delta"] == 0.5  # 2.0 * 1 * 0.25


def test_t20_cast_vs_library_descriptive():
    r = combine(50, [p_strong(evidence_kind="cast_vs_library")])
    assert r["delta"] == 0
    assert r["components"]["P:pg"]["status"] == "DESCRIPTIVE_ONLY"


def test_t21_insufficient_n():
    assert usage_raw(90, 99, 0.1)["status"] == "INSUFFICIENT_N"
    assert playgroup_raw(5, 9, 199, 500)["raw"] is None


def test_t22_ci_crossing_zero():
    assert playgroup_raw(-20.9, 17.1, 500, 500)["raw"] == 0.0


def test_t23_pilot_concentration_excluded():
    r = combine(50, [p_strong(pilot_concentration=0.5)])
    assert r["components"]["P:pg"]["status"] == "PILOT_CONCENTRATION"
    assert r["delta"] == 0


def test_t24_unknown_pilot_concentration():
    r = combine(50, [p_strong(pilot_concentration=None)])
    assert r["components"]["P:pg"]["status"] == "UNKNOWN_PILOT_CONCENTRATION"


def test_t25_guide_mention_no_bonus():
    assert guide_raw({"a": 1})["status"] == "INSUFFICIENT_SOURCES"
    assert guide_raw({})["raw"] is None


def test_t26_loop_only_guide_no_bonus():
    r = combine(50, [sig("Q", dict(votes=votes(2), loop_only=True))])
    assert r["delta"] == 0


def test_t27_finite_function_not_excluded():
    r = combine(50, [sig("Q", dict(votes=votes(2), loop_only=False))])
    assert r["delta"] > 0


def test_t28_price_invariance():
    a = combine(50, [u_strong()])
    b = combine(
        50, [sig("U", dict(n_with=700, n_decks=769, p_role=0.2, price_eur=9999), src="edhrec")]
    )
    assert a["delta"] == b["delta"]


def test_t29_ownership_invariance():
    a = combine(50, [u_strong()])
    b = combine(50, [sig("U", dict(n_with=700, n_decks=769, p_role=0.2, owned=True), src="edhrec")])
    assert a["G"] == b["G"]


def test_t30_simulation_invariance():
    a = combine(50, [u_strong()])
    b = combine(
        50, [sig("U", dict(n_with=700, n_decks=769, p_role=0.2, sim_winrate=0.99), src="edhrec")]
    )
    assert a["G"] == b["G"]


def test_t31_stale_evidence_flagged():
    r = combine(50, [u_strong(stale=True)])
    assert r["components"]["U:edhrec"]["status"] == "STALE" and r["delta"] == 0


def test_t32_no_context_mixing():
    tam = combine(60, [u_strong()])
    chulane = combine(60, [])
    assert tam["delta"] != chulane["delta"] and chulane["status"] == "BLIND_ONLY"


def test_t33_order_invariance():
    sigs = [u_strong(), p_strong(), sig("Q", dict(votes=votes(2)))]
    assert combine(50, sigs)["delta"] == combine(50, sigs[::-1])["delta"]


def test_t34_failed_import_keeps_state():
    state, ok = atomic_replace("old", "bad", lambda c: (_ for _ in ()).throw(ValueError()))
    assert state == "old" and not ok


def test_t35_uncalibrated_no_production():
    r = combine(50, [u_strong()])
    assert r["calibration"] == "NOT_ESTABLISHED" and r["production"] == "BLOCKED"


def test_t36_4p_signal_not_8p_measurement():
    r = combine(50, [p_strong(context_factor=0.25)])
    assert r["components"]["P:pg"]["context_factor"] == 0.25
    assert r["delta"] <= 0.5


def test_t37_idempotent_import():
    state, ok = atomic_replace("snap", "snap", lambda c: None)
    assert state == "snap" and ok
    assert combine(50, [u_strong()]) == combine(50, [u_strong()])


def test_t38_partial_decklist_no_denominator():
    r = combine(50, [u_strong(partial=True)])
    assert r["components"]["U:edhrec"]["status"] == "PARTIAL" and r["delta"] == 0


def test_no_renormalization_single_family():
    assert combine(50, [u_strong()])["delta"] == 1.5
    assert combine(50, [p_strong()])["delta"] == 2.0
    assert combine(50, [sig("Q", dict(votes=votes(50)))])["delta"] < 0.5


def test_guide_shrinkage():
    assert abs(guide_raw(votes(3))["raw"] - 3 / 5) < 1e-9


def test_one_signal_per_family_cap():
    a = u_strong(src="a")
    b = Signal(
        "U",
        "b",
        "other",
        "other-lineage",
        0.5,
        dict(n_with=700, n_decks=769, p_role=0.2),
        evidence_kind="inclusion",
    )
    r = combine(50, [a, b])
    assert r["delta"] == 1.5 and r["dropped_duplicate_sources"] == ["b"]


def test_pilot_concentration_nan_negative_rejected():
    for bad in (float("nan"), -0.5, 0.1500001):
        r = combine(50, [p_strong(pilot_concentration=bad)])
        assert r["delta"] == 0, bad
    assert combine(50, [p_strong(pilot_concentration=0.15)])["delta"] == 2.0


def test_evidence_kind_whitelist():
    for fam, payload, kind in [
        ("U", dict(n_with=700, n_decks=769, p_role=0.2), "simulation"),
        ("Q", dict(votes=votes(2)), "price"),
    ]:
        r = combine(50, [sig(fam, payload, evidence_kind=kind)])
        assert r["delta"] == 0, kind


def test_guide_source_identity():
    try:
        guide_raw([1, 1])
        raise AssertionError("anonymous votes accepted")
    except ValueError:
        pass
    assert guide_raw({"same": 1})["status"] == "INSUFFICIENT_SOURCES"


def test_atomic_validate_false():
    state, ok = atomic_replace("old", "bad", lambda c: False)
    assert state == "old" and not ok


def test_nan_playgroup_counts_rejected():
    for bad in (float("nan"), float("inf"), -1, 200.5, True):
        try:
            playgroup_raw(30, 40, bad, 1000)
            raise AssertionError(f"bad count accepted: {bad}")
        except ValueError:
            pass


def test_nan_quality_rejected_order_safe():
    try:
        combine(50, [u_strong(q=float("nan"))])
        raise AssertionError("nan quality accepted")
    except ValueError:
        pass


def test_empty_guide_id_rejected():
    try:
        guide_raw({"": 1, " ": 1})
        raise AssertionError("empty guide ids accepted")
    except ValueError:
        pass


def test_q_single_context_factor():
    r = combine(50, [sig("Q", dict(votes=votes(2)), context_factor=0.25)])
    assert abs(r["delta"] - 0.5 * 0.5 * 0.25) < 1e-9

def test_usage_n_with_above_n_decks_rejected():
    try:
        usage_raw(2000, 1000, 0.2)
        raise AssertionError("n_with > n_decks accepted")
    except ValueError:
        pass


def test_guide_source_case_space_variants_not_independent():
    try:
        guide_raw({"Guide-A": 1, " guide-a ": 1})
        raise AssertionError("case/space variant counted as independent source")
    except ValueError:
        pass


def test_empty_signal_identity_rejected_not_deduplicated():
    for kw in (dict(src=""),):
        try:
            combine(50, [u_strong(**kw)])
            raise AssertionError("empty source id accepted")
        except ValueError:
            pass
    bad = Signal(
        "Q", "b", "Q", "", 1.0, dict(votes=votes(2)), evidence_kind="guide"
    )
    try:
        combine(50, [u_strong(), bad])
        raise AssertionError("empty lineage id silently deduplicated")
    except ValueError:
        pass
