"""SIMULATE B2 (#1920): cost table of the paired plan form, before the start.

The table is planning arithmetic on the plan's own assumptions (pair sd, Student-t at seeds - 1
degrees of freedom, design effect), a plan and not a measurement. It names the throughput basis
(``Paired: ungemessen`` while no paired rate is measured) and warns, display only, when the budget
is below the detection limit of the target difference. A median or 90 % quantile of the pairs
until a decision is NOT built: that needs a simulation of the sequential stopping rule.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from commander_lab.studio import paired_series, plan_cost

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"
EFFECTS = (2.0, 3.0, 5.0, 8.0)


def _cost(
    budget: int, seats: int, target: float | None = None, table: int = 4
) -> dict[str, object]:
    plan = paired_series.planned_with_cost_table(
        budget, seats, table, **({} if target is None else {"target_pp": target})
    )
    cost = plan["cost_table"]
    assert isinstance(cost, dict)
    return cost


def _rows(cost: dict[str, object]) -> list[dict[str, object]]:
    rows = cost["rows"]
    assert isinstance(rows, list) and rows
    return rows


def test_table_plan_carries_cost_rows_for_2_3_5_8_pp_with_band_and_basis() -> None:
    plan = paired_series.table_plan(4, 40)
    cost = plan["cost_table"]
    assert isinstance(cost, dict)
    rows = _rows(cost)
    assert [row["effect_pp"] for row in rows] == list(EFFECTS)
    expected = {2.0: (7796, 13643), 3.0: (3470, 6073), 5.0: (1254, 2195), 8.0: (495, 867)}
    for row in rows:
        assert (row["pairs_needed_low"], row["pairs_needed_high"]) == expected[row["effect_pp"]]  # type: ignore[index]
        assert row["games_low"] == 2 * row["pairs_needed_low"]  # type: ignore[operator]
        assert row["games_high"] == 2 * row["pairs_needed_high"]  # type: ignore[operator]
    # the 5 pp row is the plan's own reference figure: one formula, one source
    row5 = rows[2]
    assert row5["pairs_needed_low"] == plan["pairs_needed_low"]
    assert row5["pairs_needed_high"] == plan["pairs_needed_high"]
    assert cost["data_class"] == "SIMULATED_RESULT"
    assert cost["tier_list_weight"] == 0
    assert cost["is_plan_not_measurement"] is True
    assert cost["band_label"] == "Planungsband, kein Median"


def test_rows_are_monotone_smaller_effect_needs_more_pairs() -> None:
    for seats, table in ((1, 4), (4, 4), (5, 5)):
        rows = _rows(_cost(80, seats, table=table))
        lows = [row["pairs_needed_low"] for row in rows]
        highs = [row["pairs_needed_high"] for row in rows]
        assert lows == sorted(lows, reverse=True) and len(set(lows)) == len(lows)
        assert highs == sorted(highs, reverse=True)
        assert all(
            low <= high  # type: ignore[operator]
            for low, high in zip(lows, highs, strict=True)
        )


def test_throughput_basis_is_paired_ungemessen_and_time_is_none() -> None:
    cost = _cost(80, 4)
    throughput = cost["throughput"]
    assert isinstance(throughput, dict)
    assert throughput["basis"] == "Paired: ungemessen"
    assert throughput["measured"] is False
    assert throughput["games_per_hour"] is None
    assert throughput["games_per_pair"] == 2
    for row in _rows(cost):
        assert row["minutes_low"] is None and row["minutes_high"] is None


def test_measured_paired_rate_gives_time_and_names_the_measurement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        plan_cost, "PAIRED_MEASURED_THROUGHPUT", plan_cost.MeasuredThroughput(600.0, "Testmessung")
    )
    cost = _cost(80, 4)
    throughput = cost["throughput"]
    assert isinstance(throughput, dict)
    assert throughput["measured"] is True and throughput["games_per_hour"] == 600.0
    assert "gemessen" in str(throughput["basis"]) and "Testmessung" in str(throughput["basis"])
    row5 = _rows(cost)[2]
    assert row5["minutes_low"] == round(2 * 1254 * 60 / 600.0, 1)
    assert row5["minutes_high"] == round(2 * 2195 * 60 / 600.0, 1)


def test_budget_80_with_target_5_pp_sets_the_flag_and_names_the_numbers() -> None:
    cost = _cost(80, 4, 5.0)
    assert cost["below_detection_limit"] is True
    assert cost["budget_pairs"] == 80 and cost["target_pp"] == 5.0
    assert (cost["target_pairs_needed_low"], cost["target_pairs_needed_high"]) == (1254, 2195)


def test_sufficient_budget_does_not_set_the_flag_boundary_exact() -> None:
    high = _cost(80, 4, 8.0)["target_pairs_needed_high"]
    assert high == 867
    assert isinstance(high, int)
    assert _cost(high, 4, 8.0)["below_detection_limit"] is False
    assert _cost(high - 1, 4, 8.0)["below_detection_limit"] is True
    assert _cost(1000, 4, 8.0)["below_detection_limit"] is False


def test_single_seed_plan_says_unknown_not_zero_and_still_flags() -> None:
    cost = _cost(4, 4, 5.0)  # four pairs at four seats: one seed, no spread between seeds
    assert cost["budget_detectable_pp_low"] is None
    assert cost["budget_detectable_pp_high"] is None
    assert cost["below_detection_limit"] is True


def test_default_target_is_the_plan_reference_effect() -> None:
    cost = _cost(80, 4)
    assert cost["target_pp"] == paired_series.PLANNING_REFERENCE_EFFECT_PP == 5.0


def test_cost_table_json_never_mentions_median_or_quantile_as_a_statistic() -> None:
    text = json.dumps(_cost(80, 4)).lower()
    for word in ("quantil", "quantile", "90 %", "p90"):
        assert word not in text, word
    assert text.count("median") == text.count("kein median") == 1
    assert "median" not in " ".join(str(k).lower() for k in _cost(80, 4))


def test_route_returns_cost_table_and_target_pp_is_validated() -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    client = TestClient(create_app())
    ok = client.get("/api/simulations/paired-plan?budget_pairs=80&table_size=4&target_pp=5").json()
    assert ok["cost_table"]["below_detection_limit"] is True
    default_target = client.get("/api/simulations/paired-plan?budget_pairs=80&table_size=4").json()
    assert default_target["cost_table"]["target_pp"] == 5.0
    # the older route without a table size stays byte-identical (no cost table, nothing new)
    plain = client.get("/api/simulations/paired-plan?budget_pairs=80&seats_per_seed=4").json()
    assert "cost_table" not in plain
    enough = client.get(
        "/api/simulations/paired-plan?budget_pairs=1000&table_size=4&target_pp=8"
    ).json()
    assert enough["cost_table"]["below_detection_limit"] is False
    assert client.get("/api/simulations/paired-plan?budget_pairs=80&target_pp=0").status_code == 422


def test_route_target_pp_has_a_real_bound_so_one_get_cannot_hold_a_worker() -> None:
    import time

    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    client = TestClient(create_app())
    for bad in ("0.01", "1e-300", "0.99", "100.5", "nan"):
        response = client.get(
            f"/api/simulations/paired-plan?budget_pairs=80&table_size=4&target_pp={bad}"
        )
        assert response.status_code == 422, bad
    for good in ("1", "1.0", "100"):
        started = time.monotonic()
        response = client.get(
            f"/api/simulations/paired-plan?budget_pairs=80&table_size=4&target_pp={good}"
        )
        assert response.status_code == 200, good
        # an unbounded target would run for minutes; a loaded CI runner needs seconds
        assert time.monotonic() - started < 15.0, good
        assert response.json()["cost_table"]["target_pp"] == float(good)


# ---- the page: plancost.js ------------------------------------------------------------------


def _run_node(body: str) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = (
        "const StudioUI = {num: (v, d = 0) => Number(v).toLocaleString('de-DE', "
        "{minimumFractionDigits: d, maximumFractionDigits: d})};\n"
        + (STATIC / "plancost.js").read_text(encoding="utf-8")
        + "\n"
        + body
    )
    done = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, check=True, timeout=30
    )
    return json.loads(done.stdout)  # type: ignore[no-any-return]


def _views(*costs: dict[str, object]) -> list[dict[str, object]]:
    body = (
        f"const costs = {json.dumps(list(costs))};\n"
        "process.stdout.write(JSON.stringify({views: costs.map(planCostView)}));\n"
    )
    views = _run_node(body)["views"]
    assert isinstance(views, list) and views
    return views  # type: ignore[return-value]


def test_page_shows_the_warning_for_budget_80_and_target_5_but_not_for_enough() -> None:
    low_view, ok_view = _views(_cost(80, 4, 5.0), _cost(1000, 4, 8.0))
    warning = low_view["warning"]
    assert isinstance(warning, str)
    assert "Budget unter der Nachweisgrenze für 5 pp" in warning
    assert "NOT_DECIDED" in warning and "80 Paare" in warning
    assert "1.254" in warning and "2.195" in warning
    assert ok_view["warning"] is None
    ok_text = json.dumps(ok_view)
    assert "Nachweisgrenze für" not in ok_text


def test_page_table_rows_basis_and_labels() -> None:
    (view,) = _views(_cost(40, 4))
    rows = view["rows"]
    assert isinstance(rows, list) and len(rows) == 4
    assert [row[0] for row in rows] == ["2 pp", "3 pp", "5 pp", "8 pp"]
    assert rows[2][1] == "1.254 bis 2.195"
    assert view["basis"] == "Durchsatz: Paired: ungemessen"
    assert all(row[-1] == "unbekannt" for row in rows)
    text = json.dumps(view, ensure_ascii=False)
    assert "Planungsband, kein Median" in text
    assert text.count("Median") == text.count("kein Median") == 1
    assert "Quantil" not in text
    assert "SIMULATED_RESULT" in text and "Ein Plan, keine Messung" in text


def test_page_single_seed_budget_detectable_is_unknown_not_zero() -> None:
    (view,) = _views(_cost(4, 4))
    text = json.dumps(view, ensure_ascii=False)
    assert "Nachweisbar mit 4 Paaren: unbekannt" in text
    assert "0,0 pp" not in text and "ab etwa 0" not in text


def test_render_builds_elements_without_innerhtml_and_keeps_the_start_untouched() -> None:
    cost = _cost(80, 4, 5.0)
    body = (
        "const h = (tag, attrs, ...kids) => ({tag, attrs: attrs || {}, kids: kids.flat()});\n"
        f"const el = renderPlanCost(h, {json.dumps(cost)});\n"
        "process.stdout.write(JSON.stringify({el}));\n"
    )
    el = _run_node(body)["el"]
    dump = json.dumps(el, ensure_ascii=False)
    assert '"tag":"table"' in dump.replace('"tag": "table"', '"tag":"table"')
    assert "Budget unter der Nachweisgrenze für 5 pp" in dump
    # display only: the form's start path is not part of this file
    source = (STATIC / "plancost.js").read_text(encoding="utf-8")
    for token in ("innerHTML", "style=", ".toFixed(", "disabled", "onsubmit"):
        assert token not in source, token


def test_hook_in_paired_js_is_display_only() -> None:
    paired = (STATIC / "paired.js").read_text(encoding="utf-8")
    assert "renderPlanCost(h, planned.cost)" in paired
    assert (STATIC / "index.html").read_text(encoding="utf-8").index("plancost.js") < (
        STATIC / "index.html"
    ).read_text(encoding="utf-8").index("paired.js")
    # The hook degrades to no table when plancost.js is not loaded.
    assert 'typeof renderPlanCost === "function"' in paired


def test_cost_warning_never_controls_paired_start() -> None:
    from tests.unit.test_seats_5_6_simulate_1702 import _paired_node

    plan = {"cost_table": _cost(80, 4, 5.0)}
    out = _paired_node(
        """
const source = fs.readFileSync('plancost.js', 'utf8');
globalThis.renderPlanCost = new Function(
  'StudioUI', source + '; return renderPlanCost;'
)(StudioUI);
let settle;
const page = mount(LOCK_AT_FOUR, PLANS, null, null, () =>
  new Promise(resolve => { settle = resolve; })
);
await flush();
const button = () => page.byId('paired-start-btn');
const costsVisible = () => page.byId('paired-plan').textContent.includes('Budget unter');
const selectDecks = () => {
  page.byId('paired-base-select').value = 'rev@base';
  page.byId('paired-variant-select').value = 'rev@variant';
};
const warningBefore = costsVisible();
const enabledDespiteWarning = !button().disabled;
await pick(page, 'paired-table-size-select', 6);
const seatLocked = button().disabled;
await pick(page, 'paired-table-size-select', 4);
selectDecks();
button().parent.fire('submit');
const pending = button().disabled;
page.remount();
await flush();
const lockedAfterRemount = button().disabled;
selectDecks();
button().parent.fire('submit');
settle({series_id: 'started'});
await flush();
console.log(JSON.stringify({warningBefore, enabledDespiteWarning, seatLocked, pending,
  lockedAfterRemount, warningAfter: costsVisible(), enabledAfter: !button().disabled,
  posts: page.calls.filter(c => c.method === 'POST').length}));
""",
        {"4|40|true|precon": plan, "6|40|true|precon": plan},
        lock_at_four=True,
    )
    assert out == {
        "warningBefore": True,
        "enabledDespiteWarning": True,
        "seatLocked": True,
        "pending": True,
        "lockedAfterRemount": True,
        "warningAfter": True,
        "enabledAfter": True,
        "posts": 1,
    }


def test_target_input_is_in_the_form_and_sent_as_target_pp() -> None:
    paired = (STATIC / "paired.js").read_text(encoding="utf-8")
    assert 'id: "paired-target-input"' in paired and "Ziel-Differenz (pp)" in paired
    assert 'min: "1"' in paired.split('id: "paired-target-input"')[0].rsplit("h(", 1)[1]
    assert "targetInput.addEventListener" in paired
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = (
        "const StudioUI = {num: (v, d = 0) => Number(v)};\n" + paired + "\nconst urls = [];\n"
        "const api = async (url) => { urls.push(url); return {}; };\n"
        "(async () => {\n"
        "  await loadPairedTablePlan(api, 80, { seats: 4, rotate: true, pod: '' }, 0, 8);\n"
        "  await loadPairedTablePlan(api, 80, { seats: 4, rotate: true, pod: '' }, 0);\n"
        "  process.stdout.write(JSON.stringify({urls, clamp: ['abc', '0.2', '250', '8', ''].map(pairedTargetPp), query: ['5', '8', ''].map(pairedTargetQuery)}));\n"
        "})();\n"
    )
    done = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, check=True, timeout=30
    )
    out = json.loads(done.stdout)
    assert "target_pp=8" in out["urls"][0] and "target_pp" not in out["urls"][1]
    assert out["clamp"] == [5, 1, 100, 8, 5]
    # the default 5 pp is not sent, so the existing plan URL stays as it was
    assert out["query"] == [None, 8, None]


def test_page_states_with_and_without_warning_follow_the_target() -> None:
    low = _cost(1000, 4, 5.0)
    enough = _cost(1000, 4, 8.0)
    low_view, ok_view = _views(low, enough)
    assert isinstance(low_view["warning"], str) and "für 5 pp" in str(low_view["warning"])
    assert ok_view["warning"] is None
