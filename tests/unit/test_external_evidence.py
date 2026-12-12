import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parents[2] / "scripts" / "analysis"))
from external_evidence import Signal, combine, usage_raw, playgroup_raw, guide_raw

def sig(fam, payload, fam_id=None, q=1.0, src="s"):
    return Signal(fam, src, fam_id or fam, "lin-"+fam, q, payload)

def test_cap_and_clamp():
    r = combine(99, [sig("P", dict(ci_low_pp=30, ci_high_pp=40, n_cast=100000, n_library=100000))])
    assert r["delta"] <= 4 and r["G"] == 100
    r = combine(1, [sig("P", dict(ci_low_pp=-40, ci_high_pp=-30, n_cast=100000, n_library=100000))])
    assert r["delta"] >= -4 and r["G"] == 0

def test_usage_min_n_and_positive_only():
    assert usage_raw(90, 99, 0.1)["raw"] is None
    assert usage_raw(10, 769, 0.5)["raw"] == 0.0          # below reference: no negative U
    assert usage_raw(700, 769, 0.2)["raw"] == 1.0          # secured >20pp deviation caps

def test_playgroup_interval_crossing_zero():
    assert playgroup_raw(-20.9, 17.1, 500, 500)["raw"] == 0.0
    assert playgroup_raw(5, 9, 199, 500)["raw"] is None     # min-n per group
    assert 0 < playgroup_raw(5, 9, 200, 200)["raw"] < 0.5   # shrinkage 200

def test_guide_shrinkage_and_cancellation():
    assert guide_raw([1, -1])["raw"] == 0.0
    assert abs(guide_raw([1, 1, 1])["raw"] - 3/5) < 1e-9
    assert guide_raw([])["raw"] is None

def test_double_counting_one_family_once():
    a = sig("U", dict(n_with=700, n_decks=769, p_role=0.2), fam_id="usage-edhrec", src="edhrec")
    b = sig("U", dict(n_with=700, n_decks=769, p_role=0.2), fam_id="usage-edhrec", src="archidekt", q=0.5)
    r = combine(50, [a, b])
    assert r["dropped_duplicate_sources"] == ["archidekt"] and r["delta"] == 4.0

def test_no_evidence_delta_zero_flagged_h_unchanged():
    r = combine(55, [])
    assert r["H"] == 55 and r["G"] == 55 and r["status"] == "NO_QUALIFYING_EVIDENCE"

def test_separate_reporting():
    r = combine(60, [sig("Q", dict(votes=[1, 1]))])
    assert r["H"] == 60 and r["delta"] == 2.0 and r["G"] == 62.0
    assert r["components"]["Q:s"]["evidence_family_id"] == "Q"
