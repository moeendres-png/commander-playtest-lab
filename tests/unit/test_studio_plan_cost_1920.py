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


# ---- #2492: local measured paired-series throughput -----------------------------------------


def _write_paired_json(
    data_folder: Path,
    series_id: str,
    *,
    status: str = "completed",
    pin: str = "1111111111111111111111111111111111111111",
    commits: object = ...,
    jars: object = ...,
    pilots: object = ...,
    policies: object = ...,
    workers: object = 4,
    games_per_jvm: object = 8,
    seats: object = 4,
    opponent_count: int = 3,
    games_played: int = 12,
    active_run_seconds: object = 360.0,
    ended_at: str = "2026-12-29T10:00:00Z",
    baseline_reuse: object = None,
    derived_games: object = None,
) -> Path:
    games_dir = data_folder / "games"
    games_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, object] = {
        "engine_commits": [pin] if commits is ... else commits,
        "bridge_jar_sha256s": ["a20b041d9d6ea21a32d69dc4a1b33317032e4538b6d7d3143c4fc570ae0ebb88"]
        if jars is ...
        else jars,
        "pilots": ["fp:pilot-v1"] if pilots is ... else pilots,
        "decision_policies": ["xmage-full-game-policy-1.0.0"] if policies is ... else policies,
    }
    if baseline_reuse is not None:
        result["baseline_reuse"] = baseline_reuse
    if derived_games is not None:
        result["derived_games"] = derived_games
    payload: dict[str, object] = {
        "series_id": series_id,
        "status": status,
        "ended_at": ended_at,
        "opponent_deck_ids": [f"opp-{i}" for i in range(opponent_count)],
        "games_played": games_played,
        "execution": {"workers": workers, "games_per_jvm": games_per_jvm},
        "result": result,
    }
    if seats is not ...:
        payload["table"] = {"seats": seats}
    if active_run_seconds is not ...:
        payload["active_run_seconds"] = active_run_seconds
    path = games_dir / f"{series_id}.paired.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_plan_cost_table_accepts_valid_explicit_throughput_and_rejects_invalid() -> None:
    valid = paired_series.planned_with_cost_table(
        80,
        4,
        4,
        measured_throughput=plan_cost.MeasuredThroughput(360.0, "lokal n=12"),
    )["cost_table"]
    assert isinstance(valid, dict)
    tp = valid["throughput"]
    assert isinstance(tp, dict)
    assert tp["measured"] is True
    assert tp["games_per_hour"] == 360.0
    assert "lokal n=12" in str(tp["basis"])
    assert _rows(valid)[2]["minutes_low"] == round(2 * 1254 * 60 / 360.0, 1)

    for bad in (
        plan_cost.MeasuredThroughput(0.0, "zero"),
        plan_cost.MeasuredThroughput(-50.0, "neg"),
        plan_cost.MeasuredThroughput(float("nan"), "nan"),
        plan_cost.MeasuredThroughput(float("inf"), "inf"),
        plan_cost.MeasuredThroughput(120.0, "   "),
        plan_cost.MeasuredThroughput(True, "bool"),  # type: ignore[arg-type]
    ):
        cost = paired_series.planned_with_cost_table(80, 4, 4, measured_throughput=bad)[
            "cost_table"
        ]
        assert isinstance(cost, dict)
        bad_tp = cost["throughput"]
        assert isinstance(bad_tp, dict)
        assert bad_tp["measured"] is False
        assert bad_tp["basis"] == "Paired: ungemessen"
        assert all(row["minutes_low"] is None for row in _rows(cost))


def test_measure_local_paired_throughput_filters_strictly(tmp_path: Path) -> None:
    pin = "1111111111111111111111111111111111111111"
    other_pin = "2222222222222222222222222222222222222222"

    # Empty store -> None
    assert (
        paired_series.measure_local_paired_throughput(tmp_path, table_size=4, engine_pin=pin)
        is None
    )

    # Below minimum (< 10 games) -> None
    _write_paired_json(tmp_path, "paired-small", pin=pin, games_played=8, active_run_seconds=240.0)
    assert (
        paired_series.measure_local_paired_throughput(tmp_path, table_size=4, engine_pin=pin)
        is None
    )

    # Qualifying series + excluded series covering every fail-closed edge
    _write_paired_json(tmp_path, "paired-good-b", pin=pin, games_played=6, active_run_seconds=180.0)
    _write_paired_json(
        tmp_path,
        "paired-good-no-table",
        pin=pin,
        seats=...,
        opponent_count=3,
        games_played=6,
        active_run_seconds=180.0,
    )
    _write_paired_json(
        tmp_path, "paired-wrong-pin", pin=other_pin, games_played=40, active_run_seconds=100.0
    )
    _write_paired_json(
        tmp_path,
        "paired-mixed-pin",
        commits=[pin, other_pin],
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(
        tmp_path,
        "paired-empty-commit-item",
        commits=[pin, ""],
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(
        tmp_path,
        "paired-none-commit-item",
        commits=[pin, None],
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(
        tmp_path,
        "paired-bad-table-seats",
        pin=pin,
        seats="bad",
        opponent_count=3,
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(
        tmp_path,
        "paired-bool-table-seats",
        pin=pin,
        seats=True,
        opponent_count=3,
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(
        tmp_path,
        "paired-mismatched-seats",
        pin=pin,
        seats=4,
        opponent_count=4,
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(
        tmp_path,
        "paired-wrong-seats",
        pin=pin,
        seats=6,
        opponent_count=5,
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(
        tmp_path,
        "paired-cancelled",
        status="cancelled",
        pin=pin,
        games_played=40,
        active_run_seconds=100.0,
    )
    _write_paired_json(tmp_path, "paired-legacy", pin=pin, games_played=40, active_run_seconds=...)
    _write_paired_json(
        tmp_path, "paired-bool-time", pin=pin, games_played=40, active_run_seconds=True
    )
    _write_paired_json(
        tmp_path, "paired-zero-time", pin=pin, games_played=40, active_run_seconds=0.0
    )
    _write_paired_json(
        tmp_path,
        "paired-reused",
        pin=pin,
        games_played=40,
        active_run_seconds=100.0,
        baseline_reuse={"enabled": True, "reused_count": 4, "reused_games": []},
    )
    _write_paired_json(
        tmp_path,
        "paired-reused-missing",
        pin=pin,
        games_played=40,
        active_run_seconds=100.0,
        baseline_reuse={"enabled": True},
    )
    _write_paired_json(
        tmp_path,
        "paired-reused-neg",
        pin=pin,
        games_played=40,
        active_run_seconds=100.0,
        baseline_reuse={"enabled": True, "reused_count": -1},
    )
    _write_paired_json(
        tmp_path,
        "paired-reused-nonmap",
        pin=pin,
        games_played=40,
        active_run_seconds=100.0,
        baseline_reuse="bad",
    )
    _write_paired_json(
        tmp_path,
        "paired-reused-bad",
        pin=pin,
        games_played=40,
        active_run_seconds=100.0,
        baseline_reuse={"enabled": True, "reused_count": True},
    )
    _write_paired_json(
        tmp_path,
        "paired-derived",
        pin=pin,
        games_played=40,
        active_run_seconds=100.0,
        derived_games={"enabled": True, "derived_count": 2},
    )
    _write_paired_json(
        tmp_path,
        "paired-no-workers",
        pin=pin,
        workers=None,
        games_played=40,
        active_run_seconds=100.0,
    )

    measured = paired_series.measure_local_paired_throughput(tmp_path, table_size=4, engine_pin=pin)
    assert measured is not None
    # 8 + 6 + 6 = 20 games in 240 + 180 + 180 = 600 s => 120.0 games/hour
    assert measured.games_per_hour == 120.0
    assert measured.source == (
        "lokaler Store, 4 Sitze, 4 Worker, 8 Partien/JVM, "
        "Pin 11111111, Bridge a20b041d, n=20 Partien aus 3 Serien"
    )

    # Cohort separation: never add across different bridge JAR / worker / games_per_jvm / pilot / policy
    cohort_dir = tmp_path / "cohorts"
    _write_paired_json(
        cohort_dir,
        "paired-c1-old",
        pin=pin,
        workers=2,
        games_per_jvm=4,
        games_played=12,
        active_run_seconds=360.0,
        ended_at="2026-12-29T09:00:00Z",
    )
    _write_paired_json(
        cohort_dir,
        "paired-c2-new",
        pin=pin,
        jars=["bbbbbbbb9d6ea21a32d69dc4a1b33317032e4538b6d7d3143c4fc570ae0ebb88"],
        workers=4,
        games_per_jvm=8,
        games_played=10,
        active_run_seconds=100.0,
        ended_at="2026-12-29T11:00:00Z",
    )
    # Different pilot cohort with <10 games must NOT be pooled into c2
    _write_paired_json(
        cohort_dir,
        "paired-c3-small-pilot",
        pin=pin,
        jars=["bbbbbbbb9d6ea21a32d69dc4a1b33317032e4538b6d7d3143c4fc570ae0ebb88"],
        pilots=["fp:pilot-v2"],
        workers=4,
        games_per_jvm=8,
        games_played=8,
        active_run_seconds=10.0,
        ended_at="2026-12-29T12:00:00Z",
    )
    picked = paired_series.measure_local_paired_throughput(cohort_dir, table_size=4, engine_pin=pin)
    assert picked is not None
    assert picked.games_per_hour == 360.0
    assert picked.source == (
        "lokaler Store, 4 Sitze, 4 Worker, 8 Partien/JVM, "
        "Pin 11111111, Bridge bbbbbbbb, n=10 Partien aus 1 Serie"
    )
    # Explicit bridge selector picks only matching cohort
    filtered = paired_series.measure_local_paired_throughput(
        cohort_dir,
        table_size=4,
        engine_pin=pin,
        bridge_jar_sha256="a20b041d9d6ea21a32d69dc4a1b33317032e4538b6d7d3143c4fc570ae0ebb88",
    )
    assert filtered is not None
    assert filtered.games_per_hour == 120.0
    assert "2 Worker, 4 Partien/JVM" in filtered.source


def test_paired_job_tracks_active_run_seconds_and_resume_semantics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from commander_lab.studio.paired_comparison import PlayedGame

    clock = {"now": 100.0}
    monkeypatch.setattr(paired_series.time, "monotonic", lambda: clock["now"])

    def _fake_play(arm: str, seed: int, seat: int) -> PlayedGame:
        clock["now"] += (
            3.125  # 4 games -> +12.5 s total elapsed (mid-run persist must not double-count)
        )
        return {
            "exposure": {
                "game_id": f"{arm}-s{seed}-t{seat}",
                "seed": seed,
                "seat": seat,
                "deck_id": "base-deck" if arm == "base" else "var-deck",
                "opponent_ids": ["o0", "o1", "o2"],
                "won": arm == "variant",
                "win_credit": 1.0 if arm == "variant" else 0.0,
                "decision_count": 10,
                "turns": 5,
            },
            "failure_class": None,
        }

    base = SimpleNamespace(deck_id="base-deck")
    var = SimpleNamespace(deck_id="var-deck")
    opps = [SimpleNamespace(deck_id=f"o{i}") for i in range(3)]
    job = paired_series.PairedSeriesJob(
        series_id="paired-elapsed-test",
        data_folder=tmp_path,
        base_ref="rev-base",
        variant_ref="rev-var",
        base_deck=base,  # type: ignore[arg-type]
        variant_deck=var,  # type: ignore[arg-type]
        opponents=opps,  # type: ignore[arg-type]
        paths_by_deck_id={},
        pod_name="precon",
        seeds=[1],
        tested_seats=[0, 1],
        budget_pairs=2,
        look_every_pairs=2,
        threshold_pp=0.0,
        significance_level=0.05,
        play_override=_fake_play,
        active_run_seconds=5.0,
    )
    job.run()
    saved = json.loads(job.series_file().read_text(encoding="utf-8"))
    assert saved["active_run_seconds"] == 17.5
    assert job.active_run_seconds == 17.5
    assert job._run_monotonic_start is None
    # Later reads must not advance finalized active_run_seconds
    clock["now"] = 500.0
    assert job.to_dict(live=False)["active_run_seconds"] == 17.5

    # Outer failure before inner try clears _run_monotonic_start
    def _boom(*_args: object, **_kwargs: object) -> object:
        clock["now"] = 207.0
        raise RuntimeError("startup boom")

    monkeypatch.setattr(paired_series.paired_comparison, "parallel_window_player", _boom)
    clock["now"] = 200.0
    fail_job = paired_series.PairedSeriesJob(
        series_id="paired-fail-elapsed",
        data_folder=tmp_path,
        base_ref="rev-base",
        variant_ref="rev-var",
        base_deck=base,  # type: ignore[arg-type]
        variant_deck=var,  # type: ignore[arg-type]
        opponents=opps,  # type: ignore[arg-type]
        paths_by_deck_id={},
        pod_name="precon",
        seeds=[1],
        tested_seats=[0, 1],
        budget_pairs=2,
        look_every_pairs=2,
        threshold_pp=0.0,
        significance_level=0.05,
        play_override=_fake_play,
        active_run_seconds=3.0,
    )
    with pytest.raises(RuntimeError, match="startup boom"):
        fail_job.run()
    assert fail_job._run_monotonic_start is None
    assert fail_job.active_run_seconds == 10.0
    clock["now"] = 999.0
    assert fail_job.to_dict(live=False)["active_run_seconds"] == 10.0

    # Resume guard: legacy missing or corrupt 0.0 with games_played > 0 -> None
    assert paired_series._resume_elapsed_seconds({}) is None
    assert (
        paired_series._resume_elapsed_seconds({"active_run_seconds": 0.0, "games_played": 2})
        is None
    )
    assert (
        paired_series._resume_elapsed_seconds({"active_run_seconds": 0.0, "games_played": 0}) == 0.0
    )
    assert (
        paired_series._resume_elapsed_seconds({"active_run_seconds": 12.5, "games_played": 2})
        == 12.5
    )
    assert paired_series._valid_elapsed_seconds(-1.0) is None
    assert paired_series._valid_elapsed_seconds(True) is None


def test_paired_plan_route_uses_local_measured_throughput(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio.simulations import canonical_xmage_engine_pin
    from commander_lab.studio.web import create_app

    # App without data_folder or studio env vars stays fail-closed
    monkeypatch.delenv("COMMANDER_LAB_STUDIO_DATA", raising=False)
    monkeypatch.delenv("COMMANDER_LAB_OWNER_DATA", raising=False)
    envless = TestClient(create_app())
    resp = envless.get("/api/simulations/paired-plan?budget_pairs=80&table_size=4").json()
    assert resp["cost_table"]["throughput"]["basis"] == "Paired: ungemessen"
    assert resp["cost_table"]["throughput"]["measured"] is False

    client = TestClient(create_app(tmp_path))
    empty = client.get("/api/simulations/paired-plan?budget_pairs=80&table_size=4").json()
    assert empty["cost_table"]["throughput"]["basis"] == "Paired: ungemessen"
    assert empty["cost_table"]["throughput"]["measured"] is False

    _write_paired_json(
        tmp_path,
        "paired-local-1",
        pin=canonical_xmage_engine_pin(),
        games_played=12,
        active_run_seconds=120.0,
    )
    measured = client.get("/api/simulations/paired-plan?budget_pairs=80&table_size=4").json()
    tp = measured["cost_table"]["throughput"]
    assert tp["measured"] is True
    assert tp["games_per_hour"] == 360.0
    assert "lokaler Store, 4 Sitze, 4 Worker, 8 Partien/JVM" in tp["basis"]
    row5 = measured["cost_table"]["rows"][2]
    assert row5["minutes_low"] == round(2 * 1254 * 60 / 360.0, 1)
    assert row5["minutes_high"] == round(2 * 2195 * 60 / 360.0, 1)
