"""Maturity R0-R3 of simulated findings in the deck builder (Q1-c, #1666).

New file because ``maturity.py`` is a new module; the route and the page are pinned here too
(the route through the experiment lab of ``test_studio_experiments``).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.engine.rules.full_game_comparison import PairedVariantResult, _apply_holm
from commander_lab.studio import maturity as m
from commander_lab.studio import number_contract as nc
from commander_lab.studio.store import StudioStore
from tests.unit import test_studio_experiments as tx
from tests.unit.test_studio_experiments import lab  # noqa: F401  (the experiment lab fixture)

pytestmark = pytest.mark.usefixtures("fixed_bridge_jar_for_the_experiment_start_gate")

STATIC = Path(m.__file__).resolve().parent / "static"
JAR = "j" * 64
FP = "f" * 64
CUR = m.Current(
    main_revision_id="rev-main", predecessor_revision_id="rev-prev", bridge_jar_sha256=JAR
)
ALL_R2 = m.Checks(positive_control=True, negative_control=True, card_competence=True)
ALL_R3 = replace(ALL_R2, pilot_audit=True)


def _pairs(
    wins: int, losses: int = 0, ties: int = 0, first_seed: int = 500
) -> list[dict[str, object]]:
    """One pair per seed: the effective p-value is then the sign test, 2 * 0.5**n for n wins."""
    diffs = [1.0] * wins + [-1.0] * losses + [0.0] * ties
    return [{"seed": first_seed + i, "difference": d} for i, d in enumerate(diffs)]


def _finding(
    sid: str,
    *,
    purpose: str | None = "confirmation",
    wins: int = 6,
    losses: int = 0,
    ties: int = 0,
    first_seed: int = 500,
    base: str = "rev-main",
    variant: str = "rev-var",
    table_hash: str = "t1",
    detectable: float | None = 20.0,
    alpha: float | None = 0.05,
    counts: bool = True,
    plan_ok: bool = True,
    sealed: bool | None = True,
    jars: list[str] | None = None,
    fingerprint: str | None = FP,
    fingerprint_now: str | None = FP,
    difference_pp: float | None = None,
    stop_reason: str = "BUDGET_EXHAUSTED",
    extra_seeds: list[int] | None = None,
    plan_range: list[int] | None = None,
) -> m.Finding:
    pairs = _pairs(wins, losses, ties, first_seed)
    n = len(pairs)
    seeds = [int(str(p["seed"])) for p in pairs]
    diff = 100.0 * (wins - losses) / n if n else None
    experiment = (
        None
        if purpose is None
        else {
            "experiment_id": f"exp-{sid}",
            "purpose": purpose,
            "table_hash": table_hash,
            "seeds": [first_seed, first_seed + n - 1] if plan_range is None else plan_range,
            "pilot_fingerprint": fingerprint,
        }
    )
    entry = {
        "series_id": sid,
        "base_ref": base,
        "variant_ref": variant,
        "counts_as_result": counts,
        "pairs_completed": n if counts else None,
        "pairs_planned": n,
        "difference_pp": diff if difference_pp is None else difference_pp,
        "bridge_jar_sha256s": [JAR] if jars is None else jars,
        "covered_by_sealed_epoch": sealed,
        "experiment": experiment,
    }
    result = {
        "pairs": pairs,
        "seeds": seeds + (extra_seeds or []),
        "pairs_censored": 0,
        "decision_alpha": alpha,
        "detectable_difference_pp": detectable,
        "stop_reason": stop_reason,
    }
    return m.Finding(sid, entry, result, plan_ok, fingerprint_now)


def _assess(*findings: m.Finding, **kw: object) -> dict[str, dict[str, object]]:
    kw.setdefault("explorations", [(100, 199)])
    kw.setdefault("hashes", {"rev-main": "h-main", "rev-prev": "h-prev", "rev-old": "h-old"})
    kw.setdefault("current", CUR)
    out = m.assess(list(findings), **kw)  # type: ignore[arg-type]
    befunde = out["befunde"]
    assert isinstance(befunde, dict)
    return befunde


# -- R0 -> R1 -> R2 -> R3, one condition at a time ------------------------------------------


def test_no_badge_without_a_counted_evaluable_result() -> None:
    got = _assess(
        _finding("none", counts=False),
        _finding("noy", wins=0, ties=6, detectable=None),
        _finding("noalpha", alpha=None),
    )
    for sid in ("none", "noy", "noalpha"):
        assert got[sid]["stufe"] is None, sid
        assert got[sid]["stufe_text"] == "kein Reifegrad (Beleg fehlt)"
        assert got[sid]["empfehlungsfaehig"] is False
    assert got["noy"]["urteil"] == m.NOT_EVALUABLE


def test_r0_exploration_control_and_legacy_never_reach_r1() -> None:
    got = _assess(
        _finding("explo", purpose="exploration"),
        _finding("ctrl", purpose="control"),
        _finding("legacy", purpose=None),
        _finding("broken", plan_ok=False),
    )
    for sid in ("explo", "ctrl", "legacy", "broken"):
        assert got[sid]["stufe"] == m.R0, sid
    assert got["ctrl"]["stufe_text"] == "R0 (Kontrolle, keine Bestätigung)"
    assert "Alt-Serie ohne Plan: höchstens R0" in got["legacy"]["hinweise"]  # type: ignore[operator]


def test_r1_needs_fresh_seeds_rechecked_when_read() -> None:
    fresh = _assess(_finding("c"))
    assert fresh["c"]["stufe"] == m.R1
    # an exploration created later on the same seeds takes R1 away (read-time check)
    stale = _assess(_finding("c"), explorations=[(100, 199), (503, 503)])
    assert stale["c"]["stufe"] == m.R0
    unmet = [c["name"] for c in stale["c"]["bedingungen"] if not c["erfuellt"]]  # type: ignore[attr-defined]
    assert "frische Seeds (disjunkt von jeder Erkundung des Decks)" in unmet


@pytest.mark.parametrize("missing", ["positive_control", "negative_control", "card_competence"])
def test_r2_needs_both_controls_and_card_competence(missing: str) -> None:
    assert _assess(_finding("c"), checks={"c": ALL_R2})["c"]["stufe"] == m.R2
    partial = replace(ALL_R2, **{missing: False})
    assert _assess(_finding("c"), checks={"c": partial})["c"]["stufe"] == m.R1


def test_r2_never_without_r1() -> None:
    got = _assess(_finding("e", purpose="exploration"), checks={"e": ALL_R3})
    assert got["e"]["stufe"] == m.R0


def test_r3_needs_pilot_audit_and_a_covered_bridge() -> None:
    assert _assess(_finding("c"), checks={"c": ALL_R3})["c"]["stufe"] == m.R3
    assert _assess(_finding("c"), checks={"c": ALL_R2})["c"]["stufe"] == m.R2
    unsealed = _finding("c", sealed=False)
    assert _assess(unsealed, checks={"c": ALL_R3})["c"]["stufe"] == m.R2
    owner = replace(ALL_R3, owner_accepts_bridge=True)
    assert _assess(unsealed, checks={"c": owner})["c"]["stufe"] == m.R3


def test_production_passes_no_checks_so_r2_is_unreachable() -> None:
    assert m.Checks() == m.NO_CHECKS
    out = m.assess([_finding("c")], explorations=[], hashes={}, current=CUR)
    assert out["befunde"]["c"]["stufe"] == m.R1  # type: ignore[index]
    assert m.GAPS in out["luecken"]  # type: ignore[operator]


# -- Holm: the engine lane's values ----------------------------------------------------------


def _engine_entry(name: str, p: float) -> PairedVariantResult:
    return PairedVariantResult(
        variant_deck_id=name,
        baseline_deck_id="base",
        pairs_completed=6,
        pairs_censored=0,
        variant_win_share=None,
        baseline_win_share=None,
        win_share_difference=1.0,
        variant_only_wins=6,
        baseline_only_wins=0,
        sign_test_p_value=p,
        verdict="VARIANT_BETTER",
        effective_p_value=p,
    )


def test_studio_holm_gives_the_values_of_full_game_comparison() -> None:
    family = [_engine_entry("a", 0.03), _engine_entry("b", 0.04), _engine_entry("c", 0.001)]
    engine = _apply_holm(family, [0.03, 0.04, 0.001], 0.05)
    studio = m.holm(family, 0.05)
    assert [e.holm_adjusted_p_value for e in studio] == [e.holm_adjusted_p_value for e in engine]
    assert [e.verdict for e in studio] == [e.verdict for e in engine]
    assert [round(e.holm_adjusted_p_value or 0, 6) for e in studio] == [0.06, 0.06, 0.003]
    assert [e.holm_withheld_verdict for e in studio] == ["VARIANT_BETTER", "VARIANT_BETTER", None]


def test_holm_in_assess_matches_the_engine_lane_on_the_same_pairs() -> None:
    a, b = _finding("a"), _finding("b", variant="rev-var2", first_seed=600)
    got = _assess(a, b)
    bases = [m.verdict_basis(f.series_id, f.result) for f in (a, b)]
    engine = _apply_holm([x for x in bases if x], [x.effective_p_value for x in bases if x], 0.05)
    assert [got[s]["holm_p"] for s in ("a", "b")] == [e.holm_adjusted_p_value for e in engine]
    assert got["a"]["effektives_p"] == pytest.approx(2 * 0.5**6)


def test_a_later_confirmation_of_the_same_family_withholds_the_verdict() -> None:
    alone = _assess(_finding("a"))
    assert alone["a"]["urteil"] == m.BETTER and alone["a"]["stufe"] == m.R1
    both = _assess(_finding("a"), _finding("b", variant="rev-var2", first_seed=600))
    assert both["a"]["urteil"] == m.NO_DIFFERENCE  # 2 * 0.03125 = 0.0625 >= 0.05
    assert "Ergebnis durch Holm zurückgehalten" in both["a"]["hinweise"]  # type: ignore[operator]
    assert any("Holm-Familie: 2" in h for h in both["a"]["hinweise"])  # type: ignore[union-attr]
    # another table is another family: never pooled
    apart = _assess(
        _finding("a"), _finding("b", variant="rev-var2", first_seed=600, table_hash="t2")
    )
    assert apart["a"]["urteil"] == m.BETTER


@pytest.mark.parametrize(
    "sibling",
    [
        {"counts": False},
        {"stop_reason": "CENSORING_LIMIT"},
        {"plan_ok": False},
        {"alpha": None},
    ],
    ids=["cancelled", "censored", "plan_broken", "no_level"],
)
def test_the_family_hangs_on_the_plan_an_unusable_sibling_never_gives_credit(
    sibling: dict[str, object],
) -> None:
    alone = _assess(_finding("a"))
    assert alone["a"]["stufe"] == m.R1 and alone["a"]["urteil"] == m.BETTER
    b = _finding("b", variant="rev-var2", first_seed=600, **sibling)  # type: ignore[arg-type]
    got = _assess(_finding("a"), b)
    assert got["a"]["holm_p"] == pytest.approx(2 * 2 * 0.5**6)  # placeholder p = 1
    assert got["a"]["urteil"] != m.BETTER
    assert any("Holm-Familie: 2" in h for h in got["a"]["hinweise"])  # type: ignore[union-attr]
    assert got["b"]["holm_p"] is None  # the placeholder shows nothing of its own


def test_without_table_hash_no_holm_and_no_r1() -> None:
    got = _assess(_finding("c", table_hash=None))  # type: ignore[arg-type]
    assert got["c"]["stufe"] == m.R0 and got["c"]["holm_p"] is None


def test_the_family_level_is_the_smallest_alpha() -> None:
    # a alone: p = 2 * 0.5**8 = 0.0078; with b (p = 1) Holm gives 0.0156: kept at 0.05, not at 0.01
    a = _finding("a", wins=8, alpha=0.05)
    b = _finding("b", variant="rev-var2", first_seed=600, wins=1, losses=1, ties=4, alpha=0.01)
    got = _assess(a, b)
    assert got["a"]["niveau"] == 0.01
    assert got["a"]["holm_p"] == pytest.approx(2 * 2 * 0.5**8)
    assert got["a"]["urteil"] == m.NO_DIFFERENCE


def test_seeds_of_a_legacy_series_or_a_played_overlap_block_r1() -> None:
    legacy = _finding("legacy", purpose=None, variant="rev-old-var")
    assert _assess(_finding("c"))["c"]["stufe"] == m.R1
    assert _assess(_finding("c"), legacy)["c"]["stufe"] == m.R0  # same seeds 500..505
    played = _finding("c", extra_seeds=[150])  # plan range fresh, a played seed is not
    assert _assess(played)["c"]["stufe"] == m.R0


def test_unrecorded_proofs_are_unknown_not_failed() -> None:
    def states(checks: m.Checks) -> dict[str, object]:
        got = _assess(_finding("c"), checks={"c": checks})
        return {c["name"]: c["zustand"] for c in got["c"]["bedingungen"]}  # type: ignore[attr-defined]

    unknown = states(m.NO_CHECKS)
    assert unknown["Positivkontrolle bestanden"] == "nicht erfasst (UNKNOWN)"
    assert unknown["Pilot-Audit für diesen Fingerabdruck"] == "nicht erfasst (UNKNOWN)"
    failed = states(replace(ALL_R2, negative_control=False))
    assert failed["Negativkontrolle bestanden"] == "durchgefallen"
    assert failed["Positivkontrolle bestanden"] == "bestanden"


def test_after_holm_the_text_claims_no_uncorrected_sensitivity() -> None:
    both = _assess(_finding("a"), _finding("b", variant="rev-var2", first_seed=600))
    assert both["a"]["urteil"] == m.NO_DIFFERENCE
    assert "nach Holm" in str(both["a"]["urteil_text"])
    assert "ab 20.0 pp" not in str(both["a"]["urteil_text"]) and both["a"]["y_pp"] is None


# -- verdict in four steps ---------------------------------------------------------------------


def test_five_zero_wins_on_the_own_level_is_undecided() -> None:
    # 5 : 0 gives p = 2 * 0.5**5 = 0.0625 > 0.05: undecided, never "belegt besser" (#1717 F4)
    got = _assess(_finding("c", wins=5))["c"]
    assert got["urteil"] == m.NO_DIFFERENCE and got["belegt"] is False
    assert got["effektives_p"] == pytest.approx(0.0625)
    assert got["urteil_text"] == (
        "kein nachweisbarer Unterschied ab 20.0 pp (y = nachweisbar mit 80 % Power)"
    )
    # the same pairs decide at a level above 0.0625 (strictly below) and not at exactly 0.0625
    assert _assess(_finding("c", wins=5, alpha=0.07))["c"]["urteil"] == m.BETTER
    assert _assess(_finding("c", wins=5, alpha=0.0625))["c"]["urteil"] == m.NO_DIFFERENCE
    # six wins do decide at 0.05: the boundary is the p-value, not the count
    assert _assess(_finding("c", wins=6))["c"]["urteil"] == m.BETTER


def test_a_futile_series_claims_no_missing_difference() -> None:
    """#2490: the rule ended the series early; that says nothing about the difference."""
    got = _assess(_finding("c", wins=5, stop_reason="FUTILITY"))["c"]
    assert got["urteil"] == m.NO_DIFFERENCE and got["belegt"] is False
    assert str(got["urteil_text"]).startswith("nicht entschieden, vorzeitig beendet")
    assert "Unterschied" not in str(got["urteil_text"]) and got["y_pp"] is None


def test_undecided_member_of_a_family_at_equal_alpha_labels_the_single_test() -> None:
    # a: 1 : 1 with 4 ties (undecided, y = 20 pp), b: another confirmation of the same family,
    # same alpha: y is the uncorrected single test's, the text says so
    a = _finding("a", wins=1, losses=1, ties=4)
    b = _finding("b", variant="rev-var2", first_seed=600, wins=1, losses=1, ties=4)
    got = _assess(a, b)["a"]
    assert got["urteil"] == m.NO_DIFFERENCE and got["y_pp"] == 20.0
    assert got["urteil_text"] == (
        "kein nachweisbarer Unterschied ab 20.0 pp (y = nachweisbar mit 80 % Power) "
        "(Einzeltest, vor Holm)"
    )
    # a single-member family is the test itself: no label
    assert "Einzeltest" not in str(_assess(a)["a"]["urteil_text"])
    # a smaller family level or a Holm withhold shows no y at all, so no label either
    low = _finding("b", variant="rev-var2", first_seed=600, wins=1, losses=1, ties=4, alpha=0.01)
    assert "Einzeltest" not in str(_assess(a, low)["a"]["urteil_text"])
    both = _assess(_finding("a"), _finding("b", variant="rev-var2", first_seed=600))
    assert "Einzeltest" not in str(both["a"]["urteil_text"])


def test_decided_or_not_evaluable_family_member_gets_no_single_test_label() -> None:
    # the label belongs to an undecided member only: its y is the uncorrected single test's
    decided = _finding("a", wins=10)  # p about 0.002: decided and kept by Holm in a family of two
    other = _finding("b", variant="rev-var2", first_seed=600, wins=1, losses=1, ties=4)
    got = _assess(decided, other)["a"]
    assert got["urteil"] == m.BETTER and got["belegt"] is True and got["y_pp"] == 20.0
    assert "Einzeltest" not in str(got["urteil_text"])
    # a contradicting stored difference is not evaluable (y is still stored): no label either
    odd = _finding("c", wins=10, difference_pp=-3.0)
    got = _assess(odd, other)["c"]
    assert got["urteil"] == m.NOT_EVALUABLE and "Einzeltest" not in str(got["urteil_text"])


def test_verdict_in_four_steps() -> None:
    # one table each: five confirmations of one table would be one Holm family
    got = _assess(
        _finding("better", table_hash="a"),
        _finding("worse", wins=0, losses=6, table_hash="b"),
        _finding("none", wins=1, losses=1, ties=4, detectable=12.5, table_hash="c"),
        _finding("unknown_y", wins=1, losses=1, ties=4, detectable=None, table_hash="d"),
        _finding("contradiction", difference_pp=-3.0, table_hash="e"),
    )
    assert got["better"]["urteil"] == m.BETTER
    assert got["worse"]["urteil"] == m.WORSE
    assert got["none"]["urteil_text"] == (
        "kein nachweisbarer Unterschied ab 12.5 pp (y = nachweisbar mit 80 % Power)"
    )
    assert got["better"]["belegt"] is True and got["none"]["belegt"] is False
    assert got["unknown_y"]["urteil"] == m.NOT_EVALUABLE  # never "ab 0 pp"
    assert got["contradiction"]["urteil"] == m.NOT_EVALUABLE
    assert {str(v["urteil"]) for v in got.values()} <= set(m.VERDICTS)


# -- state relation and "empfehlungsfähig" ----------------------------------------------------


def test_a_finding_of_another_state_is_never_shown_as_current() -> None:
    got = _assess(
        _finding("cur", base="rev-main"),
        _finding("adopted", base="rev-prev", variant="rev-main", first_seed=600),
        _finding("prev", base="rev-prev", variant="rev-x", first_seed=700, table_hash="t2"),
        _finding("old", base="rev-old", variant="rev-y", first_seed=800, table_hash="t3"),
        checks={s: ALL_R3 for s in ("cur", "adopted", "prev", "old")},
    )
    assert got["cur"]["stand"]["bezug"] == m.CURRENT  # type: ignore[index]
    assert got["adopted"]["stand"]["bezug"] == m.CURRENT  # type: ignore[index]
    assert got["prev"]["stand"]["bezug"] == m.PREDECESSOR  # type: ignore[index]
    old = got["old"]["stand"]
    assert old == {  # the state is named with its own hash, never the current one
        "bezug": m.OTHER,
        "text": "Befund zu einem anderen Stand (nicht der aktuelle)",
        "revision_id": "rev-old",
        "deck_hash": "h-old",
    }
    assert got["old"]["empfehlungsfaehig"] is False
    assert got["prev"]["empfehlungsfaehig"] is True


def test_empfehlungsfaehig_needs_r2_current_fingerprint_and_jar() -> None:
    def ok(finding: m.Finding, checks: m.Checks = ALL_R2, current: m.Current = CUR) -> bool:
        got = _assess(finding, checks={finding.series_id: checks}, current=current)
        return bool(got[finding.series_id]["empfehlungsfaehig"])

    assert ok(_finding("c"))
    assert not ok(_finding("c"), checks=m.NO_CHECKS)  # R1 only
    assert not ok(_finding("c", fingerprint_now="0" * 64))
    assert not ok(_finding("c", fingerprint=None))
    assert not ok(_finding("c", jars=["0" * 64]))
    assert not ok(_finding("c", jars=[]))
    assert not ok(_finding("c"), current=replace(CUR, bridge_jar_sha256=None))


def test_tam_gets_no_simulation_badge() -> None:
    finding = _finding("c")
    finding = replace(
        finding,
        entry={**finding.entry, "difference_ci95_pp": [10.0, 50.0]},
    )
    out = m.assess(
        [finding], explorations=[], hashes={}, current=CUR, tam=True, checks={"c": ALL_R3}
    )
    befund = out["befunde"]["c"]  # type: ignore[index]
    assert befund["stufe"] is None and befund["empfehlungsfaehig"] is False
    assert out["tam_sperre"] == m.TAM_LOCK
    assert m.TAM_LOCK in befund["empfehlungsfaehig_gruende"]
    # no result text either: only the lock, no "belegt", no p-value, no y, no leaked diffs/CI
    assert befund["urteil"] == m.NOT_EVALUABLE and befund["belegt"] is False
    assert befund["urteil_text"] == f"kein Ergebnis gezeigt ({m.TAM_LOCK})"
    assert befund["effektives_p"] is None and befund["holm_p"] is None and befund["y_pp"] is None
    verdict_obj = befund["verdict"]
    assert verdict_obj["key"] == "NOT_EVALUABLE"
    assert verdict_obj["difference_pp"] is None
    assert verdict_obj["difference_ci95_pp"] is None
    assert verdict_obj["p_value"] is None
    assert verdict_obj["y_pp"] is None
    assert verdict_obj["proven"] is False


# -- review round 2 (#1717): direction, plan range, boundary, hint below R1, truncated scan -----


def _shared_wins(sid: str, purpose: str = "confirmation") -> m.Finding:
    """20 pairs where B shares a win (credit 1/4: +0.25) and 6 pairs A wins alone (-1)."""
    pairs = [{"seed": 500 + i, "difference": 0.25} for i in range(20)]
    pairs += [{"seed": 520 + i, "difference": -1.0} for i in range(6)]
    base = _finding(sid, purpose=purpose, wins=26)
    mean_pp = 100.0 * (20 * 0.25 - 6) / 26
    entry = {**base.entry, "difference_pp": mean_pp}
    result = {**base.result, "pairs": pairs, "seeds": [500 + i for i in range(26)]}
    return replace(base, entry=entry, result=result)


@pytest.mark.parametrize("purpose", ["confirmation", "exploration"])
def test_shared_wins_mean_and_sign_test_disagree_is_not_evaluable(purpose: str) -> None:
    from commander_lab.engine.rules.full_game_comparison import sign_test_p_value

    finding = _shared_wins("c", purpose)
    # the sign test leans to B (20 : 6, p = 0.009355 by hand), the mean to A (-3.85 pp)
    assert sign_test_p_value(20, 6) == pytest.approx(0.009355, abs=1e-6)
    assert finding.entry["difference_pp"] == pytest.approx(-3.846, abs=1e-3)
    assert m.directions_conflict(finding.result) is True
    assert m.verdict_basis("c", finding.result) is None  # no direction: no verdict basis
    got = _assess(finding)["c"]
    assert got["urteil"] == m.NOT_EVALUABLE and got["belegt"] is False
    assert got["urteil_text"] == (
        "nicht auswertbar (Mittelwert und Vorzeichentest zeigen in verschiedene Richtungen)"
    )
    assert "belegt" not in str(got["urteil_text"]) and got["stufe"] is None
    # whole credits keep the engine lane's direction: 6 : 0 is the sign test's way
    plain = m.verdict_basis("p", _finding("p").result)
    assert plain is not None and plain.verdict == "VARIANT_BETTER"


def test_a_plan_range_overlapping_an_exploration_is_not_fresh() -> None:
    # played seeds 500..505 miss the exploration 550..560, the planned range 500..600 does not
    clean = _finding("c", plan_range=[500, 600])
    assert _assess(clean)["c"]["stufe"] == m.R1
    got = _assess(clean, explorations=[(100, 199), (550, 560)])["c"]
    assert got["stufe"] == m.R0
    fresh = next(c for c in got["bedingungen"] if c["stufe"] == m.R1 and "frische" in c["name"])  # type: ignore[attr-defined]
    assert fresh["erfuellt"] is False


def test_a_plan_range_touching_an_exploration_at_one_seed_is_not_fresh() -> None:
    # the planned range 500..600 contains the exploration's first seed 600; the played seeds
    # 500..505 do not, so only the closed range check sees it (#1666, lead review of #1717)
    touching = _finding("t", plan_range=[500, 600])
    got = _assess(touching, explorations=[(600, 650)])["t"]
    assert got["stufe"] == m.R0
    fresh = next(c for c in got["bedingungen"] if c["stufe"] == m.R1 and "frische" in c["name"])  # type: ignore[attr-defined]
    assert fresh["erfuellt"] is False
    # one seed further out is disjoint again
    assert _assess(touching, explorations=[(601, 650)])["t"]["stufe"] == m.R1


def test_decided_only_strictly_below_the_level() -> None:
    basis = m.verdict_basis("c", _finding("c").result)  # 6 : 0, p = 2 * 0.5**6 = 0.03125
    assert basis is not None and basis.effective_p_value == pytest.approx(0.03125)
    assert m.decide(basis, 0.03125).verdict == "NO_CLEAR_DIFFERENCE"  # p == alpha: not decided
    assert m.decide(basis, 0.03126).verdict == "VARIANT_BETTER"


def test_below_r1_a_decided_step_is_a_hint_never_belegt() -> None:
    got = _assess(
        _finding("explo", purpose="exploration"),
        _finding("legacy", purpose=None, wins=0, losses=6, first_seed=600, variant="rev-old"),
    )
    assert got["explo"]["stufe"] == m.R0 and got["legacy"]["stufe"] == m.R0
    assert got["explo"]["urteil_text"] == "Hinweis besser (Erkundung, unbestätigt; B gegenüber A)"
    assert got["legacy"]["urteil_text"] == (
        "Hinweis schlechter (Erkundung, unbestätigt; B gegenüber A)"
    )
    for sid in ("explo", "legacy"):
        assert "belegt" not in str(got[sid]["urteil_text"]) and got[sid]["belegt"] is False


def test_a_truncated_scan_makes_fresh_seeds_unknown_not_met() -> None:
    reason = "3 ältere Ergebnisdateien nicht geprüft"
    got = _assess(_finding("c"), seeds_incomplete=reason)["c"]
    assert got["stufe"] == m.R0
    fresh = next(c for c in got["bedingungen"] if "frische" in str(c["name"]))  # type: ignore[attr-defined]
    assert fresh["erfuellt"] is False and fresh["zustand"] == "unbekannt (UNKNOWN)"
    assert fresh["grund"] == f"{reason}: deren Seeds sind unbekannt"


def test_a_member_undecided_at_the_family_level_is_not_withheld_by_holm() -> None:
    # a: 6 : 0, p = 0.03125 < its own 0.05 but not below the family level 0.01: undecided there,
    # so Holm withholds nothing (deciding it at its own level would claim a withheld verdict)
    a = _finding("a", alpha=0.05)
    b = _finding("b", variant="rev-var2", first_seed=600, wins=1, losses=1, ties=4, alpha=0.01)
    got = _assess(a, b)["a"]
    assert got["niveau"] == 0.01 and got["urteil"] == m.NO_DIFFERENCE
    assert "Ergebnis durch Holm zurückgehalten" not in got["hinweise"]  # type: ignore[operator]
    # y (20 pp) holds at the own alpha 0.05 only: at 0.01 the sensitivity is unknown, and the
    # visible note says the verdict decided at 0.05 is withheld at the family level
    assert got["y_pp"] is None
    assert got["urteil_text"] == (
        "kein nachweisbarer Unterschied auf Familienniveau "
        "(Empfindlichkeit auf diesem Niveau unbekannt)"
    )
    assert "ab 20.0 pp" not in str(got["urteil_text"])
    assert (
        "Ergebnis auf dem kleineren Familienniveau zurückgehalten "
        "(auf dem eigenen Niveau der Serie entschieden)"
    ) in got["hinweise"]  # type: ignore[operator]
    # the member at the family level keeps its own y: its level is the family level
    assert _assess(a, b)["b"]["y_pp"] == 20.0


def test_mean_exactly_zero_with_a_leaning_sign_test_is_not_evaluable() -> None:
    # 24 pairs B shares a win (+0.25), 6 pairs A wins alone (-1): mean 0, sign test 24 : 6
    pairs = [{"seed": 500 + i, "difference": 0.25} for i in range(24)]
    pairs += [{"seed": 524 + i, "difference": -1.0} for i in range(6)]
    base = _finding("c", wins=30)
    finding = replace(
        base,
        entry={**base.entry, "difference_pp": 0.0},
        result={**base.result, "pairs": pairs, "seeds": [500 + i for i in range(30)]},
    )
    assert sum(float(str(p["difference"])) for p in pairs) == 0.0
    assert m.directions_conflict(finding.result) is True
    got = _assess(finding)["c"]
    assert got["urteil"] == m.NOT_EVALUABLE and got["belegt"] is False
    assert "verschiedene Richtungen" in str(got["urteil_text"])


# -- the route: production wiring, no mixing, no store write ----------------------------------


def test_route_gives_r0_and_r1_and_only_simulated_figures(
    monkeypatch: pytest.MonkeyPatch,
    lab: dict[str, object],  # noqa: F811
) -> None:
    monkeypatch.setenv("COMMANDER_LAB_CACHE_CHECK", "1")
    revs = lab["revs"]
    assert isinstance(revs, dict)
    tx._start(lab, tx._plan(revs, purpose="exploration", first_seed=100))
    tx._start(
        lab,
        tx._plan(
            revs,
            purpose="confirmation",
            first_seed=900,
            variants=[{"revision_id": revs["variant2"]}],
        ),
    )
    body = tx._history(lab)
    reife = body["reifegrad"]
    assert reife["data_class"] == "SIMULATED_RESULT"
    befunde = reife["befunde"]
    by_purpose = {
        str(item["experiment"]["purpose"]): befunde[item["series_id"]] for item in body["series"]
    }
    explo, conf = by_purpose["exploration"], by_purpose["confirmation"]
    # The lab's player lets the variant win every game: zero spread over one seed is no verdict
    # basis, so neither series gets a level (fail-closed), although the confirmation has fresh
    # seeds and its Holm step.
    for befund in (explo, conf):
        assert befund["stufe"] is None and befund["urteil"] == m.NOT_EVALUABLE
        assert befund["empfehlungsfaehig"] is False
        assert befund["n"] == 4 and befund["N"] == 4
    met = {c["name"]: c["erfuellt"] for c in conf["bedingungen"]}
    assert met["Bestätigung mit intaktem Plan"] is True
    assert met["frische Seeds (disjunkt von jeder Erkundung des Decks)"] is True
    assert met["Holm angewandt"] is True
    assert met["Positivkontrolle bestanden"] is False  # production records no controls
    explo_met = {c["name"]: c["erfuellt"] for c in explo["bedingungen"]}
    assert explo_met["Bestätigung mit intaktem Plan"] is False
    # re-checked when read: an exploration indexed after the confirmation on its seeds
    store = StudioStore.open(Path(str(lab["folder"])))
    try:
        with store.connection:
            store.connection.execute(
                "INSERT INTO experiment(experiment_id, deck_id, question, purpose, "
                "base_revision_id, first_seed, last_seed, created_at) VALUES "
                "('exp-late', 'chulane-b2', 'spät', 'exploration', ?, 900, 900, '2026-11-20')",
                (revs["base"],),
            )
    finally:
        store.close()
    again = tx._history(lab)
    conf_again = next(
        again["reifegrad"]["befunde"][item["series_id"]]
        for item in again["series"]
        if item["experiment"] and item["experiment"]["purpose"] == "confirmation"
    )
    late = {c["name"]: c["erfuellt"] for c in conf_again["bedingungen"]}
    assert late["frische Seeds (disjunkt von jeder Erkundung des Decks)"] is False
    assert conf_again["stufe"] not in (m.R1, m.R2, m.R3)
    # never mixed: every figure of the answer is one simulated class, no sum of classes
    assert body["zahlen"], "the series carry their SIMULIERT figure"
    for zahl in body["zahlen"]:
        assert nc.check(zahl) == []
        assert zahl["klasse"] == nc.SIMULIERT and zahl["data_class"] == "SIMULATED_RESULT"
    text = json.dumps(reife, ensure_ascii=False).casefold()
    for word in ("summe", "gesamt", "total", "edhrec", "playgroup", "turnier", "gezählt"):
        assert word not in text, word
    # a bounded folder scan leaves seeds of older series unknown: fresh seeds UNKNOWN, no R1
    from commander_lab.studio import deck_series

    played = sorted(Path(str(lab["folder"])).rglob("paired-*.paired.json"))
    assert played, "the lab stores its series files"
    (played[0].parent / "paired-0-unindexed.paired.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(deck_series, "SCAN_LIMIT", 0)  # the unindexed file stays unscanned
    bounded = tx._history(lab)
    assert bounded["scan_truncated"] > 0
    for befund in bounded["reifegrad"]["befunde"].values():
        fresh = next(c for c in befund["bedingungen"] if "frische" in c["name"])
        assert fresh["zustand"] == "unbekannt (UNKNOWN)" and fresh["erfuellt"] is False
        assert "ältere Ergebnisdateien nicht geprüft" in fresh["grund"]


def test_route_takes_no_checks_from_the_request() -> None:
    import inspect

    from commander_lab.studio import web

    source = inspect.getsource(web)
    route = source[source.index('@app.get("/api/decks/{deck_id}/series")') :]
    route = route[: route.index("@app.", 10)]
    assert "def deck_paired_series(deck_id: str)" in route
    assert "checks" not in route and "Checks(" not in route
    assert "cache.write" not in route  # reads only


# -- the page ----------------------------------------------------------------------------------


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed: deckseries.js evidence row NOT_RUN, not a pass")
    return node


_JS = r"""
const vm = require("vm");
const fs = require("fs");
function h(tag, attrs, ...kids) { return { tag, attrs: attrs || {}, kids: kids.flat(9).filter((k) => k !== null && k !== undefined && k !== false) }; }
const text = (n) => typeof n === "string" ? n : n.kids.map(text).join("");
const pills = (n) => typeof n === "string" ? [] : [...(n.attrs.class === "pill good" ? [text(n)] : []), ...n.kids.flatMap(pills)];
globalThis.StudioUI = { num: (v) => String(v) };
vm.runInThisContext(fs.readFileSync(__SERIES__, "utf8"));
const base = { stufe: null, stufe_text: "kein Reifegrad (Beleg fehlt)", urteil_text: "nicht auswertbar (keine Auswertungsbasis)",
  n: 4, N: 4, bezug: "Paare (abgeschlossen / geplant)", stand: { bezug: "anderer_stand", text: "Befund zu einem anderen Stand (nicht der aktuelle)" },
  empfehlungsfaehig: false, empfehlungsfaehig_gruende: ["Reifegrad unter R2"], hinweise: [] };
const none = deckSeriesEvidence(h, base);
const missing = deckSeriesEvidence(h, undefined);
const r1 = deckSeriesEvidence(h, { ...base, stufe: "R1", stufe_text: "R1 bestätigt (frische Seeds, Holm)", urteil_text: "belegt besser (B gegenüber A)",
  stand: { bezug: "aktuell", text: "Befund zum aktuellen Stand" } });
const r0 = deckSeriesEvidence(h, { ...base, stufe: "R0", stufe_text: "R0 Erkundung" });
const r0cls = (function find(n) { if (typeof n === "string") return null; if (text(n) === "R0 Erkundung" && n.tag === "span") return n.attrs.class; for (const k of n.kids) { const c = find(k); if (c) return c; } return null; })(r0);
const r2 = deckSeriesEvidence(h, { ...base, stufe: "R2", stufe_text: "R2 bestätigt mit Kontrollen", empfehlungsfaehig: true, empfehlungsfaehig_gruende: [],
  stand: { bezug: "aktuell", text: "Befund zum aktuellen Stand" } });
// belegt, not urteil, decides: a decided step below R1 (urteil belegt_*, belegt false) is a hint
// even when the answer's text claims more
const hint = deckSeriesEvidence(h, { ...base, stufe: "R0", stufe_text: "R0 Erkundung", urteil: "belegt_besser", belegt: false, urteil_text: "belegt besser (B gegenüber A)" });
const proven = deckSeriesEvidence(h, { ...base, stufe: "R1", stufe_text: "R1 bestätigt (frische Seeds, Holm)", urteil: "belegt_besser", belegt: true, urteil_text: "belegt besser (B gegenüber A)" });
const single = deckSeriesEvidence(h, { ...base, stufe: "R1", stufe_text: "R1 bestätigt (frische Seeds, Holm)", urteil: "kein_nachweisbarer_unterschied", belegt: false,
  urteil_text: "kein nachweisbarer Unterschied ab 20.0 pp (y = nachweisbar mit 80 % Power) (Einzeltest, vor Holm)" });
// the diff: only a series of exactly the two compared states, in either order
const mk = (id, a, b) => ({ series_id: id, base_ref: a, variant_ref: b, created_at: "2026-11-20T10:00:00" });
const data = { series: [mk("s1", "rev-a", "rev-b"), mk("s2", "rev-b", "rev-a"), mk("s3", "rev-a", "rev-c")],
  reifegrad: { befunde: { s1: { ...base, stufe: "R1", stufe_text: "R1 bestätigt (frische Seeds, Holm)", urteil: "belegt_besser", belegt: true, urteil_text: "belegt besser (B gegenüber A)", stand: { bezug: "aktuell", text: "Befund zum aktuellen Stand" } },
    s3: { ...base, stufe: "R1", stufe_text: "R1 bestätigt (frische Seeds, Holm)", urteil_text: "belegt schlechter (B gegenüber A)" } } } };
const diffFound = deckSeriesDiffEvidence(h, data, "rev-a", "rev-b");
const diffNone = deckSeriesDiffEvidence(h, data, "rev-a", "rev-zzz");
const diffDirty = deckSeriesDiffEvidence(h, data, "rev-a", null);
const diffBroken = deckSeriesDiffEvidence(h, null, "rev-a", "rev-b");
const diffCut = deckSeriesDiffEvidence(h, { ...data, scan_truncated: 3 }, "rev-a", "rev-zzz");
const card = deckSeriesCardEvidence(h);
const diffNoList = deckSeriesDiffEvidence(h, { reifegrad: { befunde: {} } }, "rev-a", "rev-b");
const diffBadList = deckSeriesDiffEvidence(h, { series: "x" }, "rev-a", "rev-b");
process.stdout.write(JSON.stringify({ none: [text(none), pills(none)], missing: [text(missing), pills(missing)],
  r1: [text(r1), pills(r1)], r2: [text(r2), pills(r2)], r0: [text(r0), pills(r0), r0cls],
  hint: text(hint), proven: text(proven), single: text(single),
  diffFound: [text(diffFound), pills(diffFound)], diffNone: text(diffNone), diffDirty: text(diffDirty), diffBroken: text(diffBroken), diffCut: text(diffCut), card: text(card),
  diffNoList: text(diffNoList), diffBadList: text(diffBadList),
  rowTexts: [...diffFound.kids.flatMap(function rows(n) { return typeof n === "string" ? [] : n.attrs.class === "diff-evidence-series" ? [text(n)] : n.kids.flatMap(rows); })] }));
"""


def test_evidence_row_shows_no_badge_without_proof_and_names_other_states() -> None:
    node = _node()
    script = _JS.replace("__SERIES__", json.dumps(str(STATIC / "deckseries.js")))
    done = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, timeout=30, check=True
    )
    r = json.loads(done.stdout)
    assert r["none"][1] == [] and r["missing"][1] == []  # no badge without a level
    assert "Befund zu einem anderen Stand (nicht der aktuelle)" in r["none"][0]
    assert "nicht empfehlungsfähig: Reifegrad unter R2" in r["none"][0]
    assert r["r1"][1] == ["R1 bestätigt (frische Seeds, Holm)"]
    assert "n/N 4 / 4 Paare (abgeschlossen / geplant)" in r["r1"][0]
    assert r["r2"][1] == ["R2 bestätigt mit Kontrollen", "empfehlungsfähig"]
    assert r["r0"][1] == [] and r["r0"][2] == "pill"  # R0 exploration: neutral, never green


def test_verdict_reads_belegt_the_diff_shows_only_the_exact_pair_and_cards_say_no_finding() -> None:
    node = _node()
    script = _JS.replace("__SERIES__", json.dumps(str(STATIC / "deckseries.js")))
    r = json.loads(
        subprocess.run(
            [node, "-e", script], capture_output=True, text=True, timeout=30, check=True
        ).stdout
    )
    # below R1 urteil says belegt_besser, belegt is false: shown as a hint, never as proven
    assert "Hinweis besser (nicht belegt" in r["hint"] and "belegt besser (B" not in r["hint"]
    assert "Ergebnis (simuliert): belegt besser (B gegenüber A)" in r["proven"]
    # the single-test label of the answer is shown as it is
    assert "(Einzeltest, vor Holm)" in r["single"]
    # the diff: the exact pair in either order (A/B named), another pair's series never
    found, found_pills = r["diffFound"]
    assert (
        "Serie vom 2026-11-20 10:00 · Tisch unbekannt · Tischgröße unbekannt: A = Vergleichsbasis, B = geöffneter Stand"
        in found
    )
    assert "A = geöffneter Stand, B = Vergleichsbasis" in found
    assert "belegt besser (B gegenüber A)" in found and "belegt schlechter" not in found
    assert found_pills == ["R1 bestätigt (frische Seeds, Holm)"]  # s2 has no finding: no badge
    assert "kein Reifegrad (kein Befund)" in found
    for key in ("diffNone", "diffDirty", "diffBroken", "diffCut"):
        assert "kein Befund" in r[key] and "belegt" not in r[key].replace("kein Befund", "")
    assert "der geöffnete Stand ist nicht gespeichert" in r["diffDirty"]
    assert "nicht gelesen werden (unbekannt, nicht 0)" in r["diffBroken"]
    assert "ältere Serien nicht geprüft" in r["diffCut"]
    assert "keine Serie je Karte gespeichert" in r["card"] and "unbekannt, nicht 0" in r["card"]
    # a missing or non-array series list drops only the evidence row, with the honest text
    for key in ("diffNoList", "diffBadList"):
        assert "kein Befund" in r[key] and "keine Serienliste" in r[key]
    # A and B are named per series on its own row: s1 base = A, s2 reversed
    first, second = r["rowTexts"]
    assert "A = Vergleichsbasis, B = geöffneter Stand" in first and "belegt besser" in first
    assert "A = geöffneter Stand, B = Vergleichsbasis" in second
    assert "A = geöffneter Stand" not in first and "A = Vergleichsbasis" not in second


_JS_DIFF = r"""
const vm = require("vm");
const fs = require("fs");
function h(tag, attrs, ...kids) { return { tag, attrs: attrs || {}, kids: kids.flat(9).filter((k) => k !== null && k !== undefined && k !== false) }; }
const text = (n) => typeof n === "string" ? n : n.kids.map(text).join("");
const shape = (n) => typeof n === "string" ? "#text" : `${n.tag}.${n.attrs.class || ""}${n.attrs.id ? "#" + n.attrs.id : ""}`;
const anyPill = (n) => typeof n !== "string" && (/pill/.test(n.attrs.class || "") || n.kids.some(anyPill));
globalThis.StudioUI = { num: (v) => String(v) };
vm.runInThisContext(fs.readFileSync(__SERIES__, "utf8"));
const base = { stufe: null, stufe_text: "kein Reifegrad (Beleg fehlt)", urteil_text: "nicht auswertbar (keine Auswertungsbasis)",
  n: 4, N: 4, bezug: "Paare (abgeschlossen / geplant)", stand: { bezug: "anderer_stand", text: "Befund zu einem anderen Stand (nicht der aktuelle)" },
  empfehlungsfaehig: false, empfehlungsfaehig_gruende: ["Reifegrad unter R2"], hinweise: [] };
// a pair without main and without its predecessor: rev-x (opened) against rev-y (comparison base)
const mk = (id, a, b, pod) => ({ series_id: id, base_ref: a, variant_ref: b, created_at: "2026-11-20T10:00:00", pod });
const data = { series: [mk("t1", "rev-y", "rev-x", "pod-1"), mk("t2", "rev-y", "rev-x", "pod-2"), mk("t3", "rev-x", "rev-y", null)],
  reifegrad: { befunde: { t1: base, t2: base, t3: base } } };
const found = deckSeriesDiffEvidence(h, data, "rev-y", "rev-x");
const variants = [found, deckSeriesDiffEvidence(h, data, "rev-y", null), deckSeriesDiffEvidence(h, null, "rev-y", "rev-x"),
  deckSeriesDiffEvidence(h, data, "rev-y", "rev-zzz"), deckSeriesDiffEvidence(h, { series: "x" }, "rev-y", "rev-x")];
const unknownPairs = [deckSeriesEvidence(h, { ...base, n: null, N: null }), deckSeriesEvidence(h, { ...base, n: null, N: 4 }), deckSeriesEvidence(h, { ...base, n: 3, N: null })];
const card = deckSeriesCardEvidence(h);
// the most common case: the opened state is main, the finding says "Befund zum aktuellen Stand"
const mainData = { series: [mk("m1", "rev-prev", "rev-main", "pod-1")],
  reifegrad: { befunde: { m1: { ...base, stand: { bezug: "aktuell", text: "Befund zum aktuellen Stand" } } } } };
const mainCase = deckSeriesDiffEvidence(h, mainData, "rev-prev", "rev-main");
const lastNode = (n) => n.kids[n.kids.length - 1];
// the "no series" nodes, whole: complete list, cut by 200 series (truncated), cut by scan limit
const noSeries = deckSeriesDiffEvidence(h, data, "rev-y", "rev-zzz");
const noSeriesTruncated = deckSeriesDiffEvidence(h, { ...data, truncated: true }, "rev-y", "rev-zzz");
const noSeriesScanCut = deckSeriesDiffEvidence(h, { ...data, scan_truncated: 3 }, "rev-y", "rev-zzz");
(async () => {
  const urls = [];
  const ok = await deckSeriesLoad(async (url) => { urls.push(url); return { series: [] }; }, "deck 1");
  const failed = await deckSeriesLoad(async () => { throw new Error("HTTP 500"); }, "deck 1");
  process.stdout.write(JSON.stringify({
    kids: found.kids.map(shape), id: found.attrs.id,
    series: found.kids.filter((k) => typeof k !== "string" && k.attrs.class === "diff-evidence-series").map((k) => ({ kids: k.kids.map(shape), texts: k.kids.map(text) })),
    allTexts: variants.map(text), unknownPairs: unknownPairs.map(text),
    card, cardPill: anyPill(card), loadOk: ok, loadFailed: failed, urls,
    mainCase: { kids: mainCase.kids.map(shape), series: mainCase.kids.filter((k) => typeof k !== "string" && k.attrs.class === "diff-evidence-series").map((k) => k.kids.map(text)) },
    noSeries: lastNode(noSeries), noSeriesTruncated: lastNode(noSeriesTruncated), noSeriesScanCut: lastNode(noSeriesScanCut),
  }));
})();
"""


# #1729 delta review P3-1: neutral on which state is opened. In the most common case the opened
# state is main and the finding below says "Befund zum aktuellen Stand"; the line must not
# contradict it, so it never claims the finding is about (or is not about) the opened state.
REFERENCE_LINE = (
    "Stand-Bezug des Befunds darunter: gemessen an main bzw. dessen direktem Vorgänger, "
    "unabhängig davon, welcher Stand geöffnet ist."
)


def _run_diff_js() -> dict[str, object]:
    node = _node()
    script = _JS_DIFF.replace("__SERIES__", json.dumps(str(STATIC / "deckseries.js")))
    done = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, timeout=30, check=True
    )
    result: dict[str, object] = json.loads(done.stdout)
    return result


def test_the_diff_names_the_opened_state_the_table_and_the_main_reference() -> None:
    # #1729 review P2-1: the opened state is "geöffneter Stand", never "aktueller Stand" (that is
    # main in the finding's own text); a pair without main and without its predecessor
    r = _run_diff_js()
    assert len(r["allTexts"]) == 5  # type: ignore[arg-type]
    for text in r["allTexts"]:  # type: ignore[union-attr]
        assert "aktueller Stand" not in text and "aktuelle Stand" not in text, text
    series = r["series"]
    assert isinstance(series, list) and len(series) == 3
    headers = [item["texts"][0] for item in series]
    # the table and the date tell two series of the same pair apart; no table is "unbekannt"
    assert headers == [
        "Serie vom 2026-11-20 10:00 · Tisch pod-1 · Tischgröße unbekannt: A = Vergleichsbasis, B = geöffneter Stand",
        "Serie vom 2026-11-20 10:00 · Tisch pod-2 · Tischgröße unbekannt: A = Vergleichsbasis, B = geöffneter Stand",
        "Serie vom 2026-11-20 10:00 · Tisch unbekannt · Tischgröße unbekannt: A = geöffneter Stand, B = Vergleichsbasis",
    ]
    expected_other_evidence = (
        "kein Reifegrad (Beleg fehlt)"
        "Ergebnis (simuliert): nicht auswertbar (keine Auswertungsbasis) · "
        "n/N 4 / 4 Paare (abgeschlossen / geplant) · Tischgröße unbekannt"
        "Befund zu einem anderen Stand (nicht der aktuelle)"
        "nicht empfehlungsfähig: Reifegrad unter R2"
    )
    for item in series:
        assert item["texts"][1] == REFERENCE_LINE
        assert "n/N 4 / 4 Paare (abgeschlossen / geplant)" in item["texts"][2]
        assert "Befund zu einem anderen Stand (nicht der aktuelle)" in item["texts"][2]
        assert item["texts"][2] == expected_other_evidence
    assert "der geöffnete Stand ist nicht gespeichert" in r["allTexts"][1]  # type: ignore[index]


def test_the_reference_line_is_neutral_when_the_opened_state_is_main() -> None:
    # #1729 delta review P3-1: opened state = main, the finding says "Befund zum aktuellen
    # Stand"; both pairs (main case and non-main case) are pinned exactly and the line never
    # claims the finding is (or is not) about the opened state
    r = _run_diff_js()
    main = r["mainCase"]
    assert isinstance(main, dict)
    assert main["kids"] == ["h3.", "p.note note-compact", "div.diff-evidence-series"]
    (texts,) = main["series"]
    assert texts[0] == (
        "Serie vom 2026-11-20 10:00 · Tisch pod-1 · Tischgröße unbekannt: A = Vergleichsbasis, B = geöffneter Stand"
    )
    assert texts[1] == REFERENCE_LINE
    expected_main_evidence = (
        "kein Reifegrad (Beleg fehlt)"
        "Ergebnis (simuliert): nicht auswertbar (keine Auswertungsbasis) · "
        "n/N 4 / 4 Paare (abgeschlossen / geplant) · Tischgröße unbekannt"
        "Befund zum aktuellen Stand"
        "nicht empfehlungsfähig: Reifegrad unter R2"
    )
    assert "n/N 4 / 4 Paare (abgeschlossen / geplant)" in texts[2]
    assert "Befund zum aktuellen Stand" in texts[2]
    assert texts[2] == expected_main_evidence
    # non-main case: the very same line, next to a finding of another state with exact n/N
    for item in r["series"]:  # type: ignore[union-attr]
        assert item["texts"][1] == REFERENCE_LINE
        assert "n/N 4 / 4 Paare (abgeschlossen / geplant)" in item["texts"][2]
        assert "Befund zu einem anderen Stand (nicht der aktuelle)" in item["texts"][2]
    for line in (REFERENCE_LINE, texts[1]):
        assert "nicht auf den geöffneten" not in line and "bezogen auf den geöffneten" not in line
        assert (
            "aktuellen Stand" not in line
            and "belegt" not in line
            and "empfehlungsfähig" not in line
        )
        assert "unabhängig davon, welcher Stand geöffnet ist" in line


def test_the_no_series_node_is_exact_and_names_the_cut_never_zero() -> None:
    # #1729 delta review P3-2 (M12) and P3-3 (M18): the whole node is pinned. A cut by 200 series
    # (truncated, no scan_truncated) and a cut by the file limit both name "ältere Serien nicht
    # geprüft"; the plain case does not; the text says "unbekannt, nicht 0", never "0 Paare"
    r = _run_diff_js()
    stem = "kein Befund: keine gespeicherte Serie für genau diese beiden Stände"

    def node(text: str) -> dict[str, object]:
        return {"tag": "p", "attrs": {"class": "muted"}, "kids": [text]}

    assert r["noSeries"] == node(f"{stem} (unbekannt, nicht 0).")
    assert r["noSeriesTruncated"] == node(
        f"{stem} (ältere Serien nicht geprüft) (unbekannt, nicht 0)."
    )
    assert r["noSeriesScanCut"] == node(
        f"{stem} (ältere Serien nicht geprüft) (unbekannt, nicht 0)."
    )


def test_the_diff_evidence_children_are_exact_no_extra_line_and_no_sum() -> None:
    # #1729 review M4b: a syntax guard is not enough; the block holds the title, the note and one
    # block per series, each exactly header, main reference and evidence row; nothing else
    r = _run_diff_js()
    assert r["id"] == "diff-evidence"
    assert r["kids"] == ["h3.", "p.note note-compact"] + ["div.diff-evidence-series"] * 3
    for item in r["series"]:  # type: ignore[union-attr]
        assert item["kids"] == ["p.muted", "p.muted", "div.evidence-row"]
    assert len(r["allTexts"]) == 5  # type: ignore[arg-type]
    for text in r["allTexts"]:  # type: ignore[union-attr]
        assert "Summe" not in text and "insgesamt" not in text


def test_unknown_pairs_stay_unknown_never_zero() -> None:
    # #1729 review M2b: a missing n or N is "Paare unbekannt", never "n/N 0"
    r = _run_diff_js()
    assert len(r["unknownPairs"]) == 3  # type: ignore[arg-type]
    for text in r["unknownPairs"]:  # type: ignore[union-attr]
        assert "Paare unbekannt" in text and "n/N" not in text, text


def test_a_failed_series_read_is_named_as_such_not_as_an_empty_list() -> None:
    # #1729 review M12: a read error gives null ("konnten nicht gelesen werden"), never an empty
    # list that would read as "keine gespeicherte Serie"
    r = _run_diff_js()
    assert r["loadFailed"] is None and r["loadOk"] == {"series": []}
    assert r["urls"] == ["/api/decks/deck%201/series"]
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    diff = app[app.index("async function renderDiff") : app.index("function pollBatch")]
    assert "const seriesData = await deckSeriesLoad(api, state.deckId);" in diff
    assert diff.index("deckSeriesLoad(") < diff.index(
        "if (token !== state.renderToken) return;\n    box.append(deckSeriesDiffEvidence"
    )


def test_the_card_and_swap_cells_are_exactly_the_no_finding_text() -> None:
    # #1729 review P2-2 (M8a, M8c): the column has no data path yet; the cell is a fixed text, no
    # pill, no "belegt", "R1" or "empfehlungsfähig"
    r = _run_diff_js()
    assert r["card"] == {
        "tag": "span",
        "attrs": {"class": "muted evidence-card"},
        "kids": ["kein Befund (keine Serie je Karte gespeichert; unbekannt, nicht 0)"],
    }
    assert r["cardPill"] is False
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    cut = (STATIC / "cutlab.js").read_text(encoding="utf-8")
    swap_lines = [line.strip() for line in app.splitlines() if "deckSeriesCardEvidence(" in line]
    assert swap_lines == ['h("td", {}, deckSeriesCardEvidence(h)),']
    assert app.count('h("th", {}, "Simulation (simulated, evidence maturity)"),') == 1
    cut_lines = [line.strip() for line in cut.splitlines() if "deckSeriesCardEvidence(" in line]
    assert cut_lines == [
        'h("p", { id: "cut-evidence", class: "muted" }, '
        '(cutlabGerman ? "Simulation (SIMULIERT, Reifegrad): " : "Simulation (SIMULATED, maturity): "), '
        "deckSeriesCardEvidence(h)),"
    ]
    for line in swap_lines + cut_lines:
        for word in ("belegt", "R1", "R2", "R3", "empfehlungsfähig", "pill"):
            assert word not in line, (word, line)


def test_the_diff_and_the_cut_swap_surfaces_are_wired_without_forbidden_patterns() -> None:
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    diff = app[app.index("async function renderDiff") : app.index("function pollBatch")]
    assert "deckSeriesDiffEvidence(h, seriesData, state.diffBaseRev" in diff
    assert "state.dirty ? null : state.baseRevision" in diff  # an unsaved state has no finding
    swap = app[app.index("async function renderSwapBox") :]
    assert (
        "Simulation (simulated, evidence maturity)" in swap and "deckSeriesCardEvidence(h)" in swap
    )
    cut = (STATIC / "cutlab.js").read_text(encoding="utf-8")
    assert 'id: "cut-evidence"' in cut and "deckSeriesCardEvidence(h)" in cut
    series = (STATIC / "deckseries.js").read_text(encoding="utf-8")
    tail = series[series.index("function deckSeriesDiffEvidence") :]
    for source in (diff, tail):
        for forbidden in ("innerHTML", "outerHTML", "style:", "style=", ".toFixed(", "eval("):
            assert forbidden not in source, forbidden
    # no figure of this surface enters a sum or the tier list
    assert "+=" not in tail and "reduce(" not in tail


def test_evidence_row_static_guards() -> None:
    js = (STATIC / "deckseries.js").read_text(encoding="utf-8")
    row = js[js.index("function deckSeriesEvidence") : js.index("function deckSeriesRefLabel")]
    for forbidden in ("innerHTML", "outerHTML", "style:", "eval(", "EDHREC", "Playgroup", "+="):
        assert forbidden not in row, forbidden
    # the badge and the flag come only from the answer, never from a local rule
    assert re.search(r"befund\.stufe \?", row) and "befund.empfehlungsfaehig" in row
    verdict_fn = js[
        js.index("function deckSeriesVerdictText") : js.index("function deckSeriesEvidence")
    ]
    assert "befund.belegt === true" in verdict_fn  # the verdict reads belegt, not urteil alone
    assert "deckSeriesVerdictText(befund)" in row and "befund.urteil_text" not in row
    assert "R2" not in row and "R3" not in row


def test_validity_block_omissions_unknown_never_zero_and_deck_series_legacy_fallback() -> None:
    """#1527: missing pilot_omissions is always 'unbekannt'/None (never 0) and legacy series
    records without validity_block still receive one from deck_series._entry."""
    from commander_lab.studio.deck_series import _entry
    from commander_lab.studio.simulations import build_validity_block, compute_seat_curve

    sc = compute_seat_curve(
        [{"winner_seats": [0], "seed": 0}, {"winner_seats": [1], "seed": 1}],
        table_size=4,
    )
    vb_none = build_validity_block(seat_curve=sc, pilot_omissions=None)
    assert vb_none["pilot_omissions"]["status"] == "unbekannt"
    assert vb_none["pilot_omissions"]["series"] is None
    assert vb_none["pilot_omissions"]["by_seat"] is None
    assert vb_none["pilot_omissions"]["display"] == "unbekannt"

    vb_empty = build_validity_block(seat_curve=sc, pilot_omissions={})
    assert vb_empty["pilot_omissions"]["status"] == "unbekannt"
    assert vb_empty["pilot_omissions"]["series"] is None

    legacy = _entry(
        {
            "series_id": "legacy-1527",
            "base_ref": "chulane@a",
            "variant_ref": "chulane@b",
            "pod": "precon",
            "status": "completed",
            "result": {"pairs_completed": 4, "tested_seats": [0, 1, 2, 3]},
        },
        "completed",
    )
    assert isinstance(legacy["validity_block"], dict)
    assert legacy["validity_block"]["data_class"] == "SIMULATED_RESULT"
    assert legacy["validity_block"]["pilot_omissions"]["status"] == "unbekannt"
    assert "keine Aussage über menschliches Spiel." in str(
        legacy["validity_block"]["validity_statement"]
    )


def test_withdrawn_plans_are_excluded_from_holm_and_explorations(tmp_path: Path) -> None:
    """Owner 5a (#1658): a withdrawn confirmation does not inflate the Holm family of active
    confirmations, and a withdrawn exploration does not block fresh seeds."""
    active_conf = _finding("s-active", wins=6, first_seed=500, alpha=0.05)
    withdrawn_conf = _finding("s-withdrawn", wins=0, first_seed=600, counts=False, alpha=None)
    withdrawn_exp = dict(withdrawn_conf.entry["experiment"])  # type: ignore[arg-type]
    withdrawn_exp["status"] = "withdrawn"
    withdrawn_entry = {**withdrawn_conf.entry, "experiment": withdrawn_exp}
    withdrawn_finding = replace(withdrawn_conf, entry=withdrawn_entry)

    # Compare against an active (non-withdrawn) unplayed confirmation in the same family
    unplayed_active = _finding("s-unplayed", wins=0, first_seed=600, counts=False, alpha=None)

    res_with_withdrawn = m.assess(
        [active_conf, withdrawn_finding],
        explorations=[],
        hashes={"rev-main": "h1", "rev-var": "h2"},
        current=CUR,
    )
    res_with_active = m.assess(
        [active_conf, unplayed_active],
        explorations=[],
        hashes={"rev-main": "h1", "rev-var": "h2"},
        current=CUR,
    )
    bef_withdrawn = res_with_withdrawn["befunde"]["s-active"]  # type: ignore[index]
    bef_active = res_with_active["befunde"]["s-active"]  # type: ignore[index]
    # 6 wins -> p = 2 * 0.5**6 = 0.03125 < 0.05; with m=1 (withdrawn excluded) -> belegt_besser!
    assert bef_withdrawn["stufe"] == m.R1
    assert bef_withdrawn["urteil"] == m.BETTER
    assert any("1 Bestätigung(en)" in note for note in bef_withdrawn["hinweise"])
    # With m=2 (active sibling) -> Holm adjusted p = 0.0625 >= 0.05 -> withheld!
    assert bef_active["urteil"] == m.NO_DIFFERENCE
    assert any("2 Bestätigung(en)" in note for note in bef_active["hinweise"])

    # _explorations excludes withdrawn explorations from the store
    store = StudioStore.open(tmp_path)
    try:
        with store.connection:
            store.connection.execute(
                "INSERT INTO experiment(experiment_id, deck_id, question, purpose, "
                "base_revision_id, first_seed, last_seed, status, created_at) "
                "VALUES ('exp-w1', 'd1', 'q', 'exploration', 'r1', 100, 110, 'withdrawn', '2026'), "
                "('exp-a1', 'd1', 'q', 'exploration', 'r1', 200, 210, 'active', '2026')"
            )
        assert m._explorations(store.connection, "d1") == [(200, 210)]
    finally:
        store.close()


def test_maturity_notes_shared_baseline_arm_and_fails_closed_without_spot_check() -> None:
    """#1589: reused baseline arms add Holm correlation note and require >=1 verified spot-check."""
    f_ok = _finding("s-reuse-ok", wins=8, first_seed=10, alpha=0.05)
    f_ok = replace(
        f_ok,
        entry={
            **f_ok.entry,
            "baseline_reuse": {
                "enabled": True,
                "reused_count": 3,
                "played_count": 1,
                "total_base_games": 4,
                "spot_checks_planned": 1,
                "spot_checks_verified": 1,
                "spot_checks_failed": 0,
            },
        },
    )
    f_bad = _finding("s-reuse-bad", wins=8, first_seed=20, alpha=0.05)
    f_bad = replace(
        f_bad,
        entry={
            **f_bad.entry,
            "baseline_reuse": {
                "enabled": True,
                "reused_count": 3,
                "played_count": 0,
                "total_base_games": 3,
                "spot_checks_planned": 0,
                "spot_checks_verified": 0,
                "spot_checks_failed": 0,
            },
        },
    )
    f_bool = _finding("s-reuse-bool", wins=8, first_seed=30, alpha=0.05)
    f_bool = replace(
        f_bool,
        entry={
            **f_bool.entry,
            "baseline_reuse": {
                "enabled": True,
                "reused_count": 3,
                "played_count": 1,
                "total_base_games": 4,
                "spot_checks_verified": True,  # bool must NEVER pass as int >= 1
                "spot_checks_failed": 0,
            },
        },
    )
    f_fail = _finding("s-reuse-fail", wins=8, first_seed=40, alpha=0.05)
    f_fail = replace(
        f_fail,
        entry={
            **f_fail.entry,
            "baseline_reuse": {
                "enabled": True,
                "reused_count": 0,
                "played_count": 4,
                "total_base_games": 4,
                "spot_checks_verified": 1,
                "spot_checks_failed": 1,  # failed spot-check always blocks fail-closed
            },
        },
    )
    res = m.assess(
        [f_ok, f_bad, f_bool, f_fail],
        explorations=[],
        hashes={"rev-main": "h1", "rev-var": "h2"},
        current=CUR,
    )
    ok_bef = res["befunde"]["s-reuse-ok"]  # type: ignore[index]
    assert ok_bef["stufe"] == m.R1
    assert ok_bef["belegt"] is True
    assert any("Geteilter Basis-Arm (#1589)" in note for note in ok_bef["hinweise"])
    assert any("Gegenprobe 1 / 1 identisch" in note for note in ok_bef["hinweise"])
    assert any(
        "Holm-Bonferroni bleibt ohne Unabhängigkeitsannahme gültig" in note
        for note in ok_bef["hinweise"]
    )
    for bad_id in ("s-reuse-bad", "s-reuse-bool", "s-reuse-fail"):
        bef = res["befunde"][bad_id]  # type: ignore[index]
        assert bef["stufe"] is None, bad_id
        assert bef["belegt"] is False, bad_id
        assert "belegt" not in str(bef["urteil_text"]), (bad_id, bef["urteil_text"])
        cond = next(c for c in bef["bedingungen"] if "Basis-Wiederverwendung" in str(c["name"]))
        assert cond["erfuellt"] is False and cond["stufe"] == m.R0, bad_id
        assert (
            "Basis-Wiederverwendung ohne bestandene Stichproben-Gegenprobe"
            in bef["empfehlungsfaehig_gruende"]
        ), bad_id


def test_copied_variant_games_need_a_passed_repeat_and_are_named() -> None:
    """#2523: copied games are named with n/N; without a passed repeat there is no maturity."""

    def finding(name: str, first_seed: int, **counts: object) -> m.Finding:
        found = _finding(name, wins=8, first_seed=first_seed, alpha=0.05)
        derived = {"derived_count": 3, "total_variant_games": 10, "spot_checks_verified": 1}
        derived |= {"spot_checks_failed": 0, **counts}
        return replace(found, entry={**found.entry, "derived_games": derived})

    findings = [
        finding("ok", 10),
        finding("none", 20, derived_count=0, spot_checks_verified=0),
        finding("replayed", 30, derived_count=0, spot_checks_failed=1),
        finding("unchecked", 40, spot_checks_verified=0),
        finding("bool", 50, spot_checks_verified=True),
        finding("failed", 60, spot_checks_failed=1),
        finding("unknown", 70, derived_count=None),
        finding("negative", 80, derived_count=-1),
    ]
    bad_shape = replace(
        _finding("badshape", wins=8, first_seed=90, alpha=0.05),
        entry={
            **_finding("badshape", wins=8, first_seed=90, alpha=0.05).entry,
            "derived_games": "oops",
        },
    )
    findings.append(bad_shape)
    res = m.assess(
        findings, explorations=[], hashes={"rev-main": "h1", "rev-var": "h2"}, current=CUR
    )
    befunde = res["befunde"]
    assert isinstance(befunde, dict)
    assert befunde["ok"]["stufe"] == m.R1
    assert any("3 / 10 Partien der Variante abgeleitet" in n for n in befunde["ok"]["hinweise"])
    for name in ("none", "replayed"):  # nothing was copied: every game of the result was played
        assert befunde[name]["stufe"] == m.R1
        assert not any("abgeleitet" in n for n in befunde[name]["hinweise"])
    assert any("Kopie verworfen" in n for n in befunde["replayed"]["hinweise"])
    for name in ("unchecked", "bool", "failed", "unknown", "negative"):
        assert befunde[name]["stufe"] is None, name
        reasons = befunde[name]["empfehlungsfaehig_gruende"]
        assert "Abgeleitete Partien ohne bestandene Stichprobe" in reasons, name
    assert befunde["badshape"]["stufe"] is None
    assert "Abgeleitete Partien nicht lesbar" in befunde["badshape"]["empfehlungsfaehig_gruende"]
