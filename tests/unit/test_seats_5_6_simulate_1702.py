"""SIMULATE at five and six seats behind the seat lock (#1702, Refs #1661, #1656, #1681).

Release draft (Refs #1661, not merged before the Owner's release): ``launch.MAX_RELEASED_SEATS``
(the SIMULATE lock) and ``MAX_RELEASED_PLAY_SEATS`` (the PLAY lock) are both 6 in this draft.
Both states stay tested: the shipped value, and the lock set back to 4 in memory (``monkeypatch``),
so the lock logic does not rot. The bridge is a test bridge (``play_override``: synthetic
exposures with N seat rows), no real engine ran: NOT_RUN.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError
from starlette.testclient import TestClient

from commander_lab.studio import launch, paired_comparison, paired_series
from commander_lab.studio.card_outcomes import outcomes_for_folder
from commander_lab.studio.store import StudioStore
from commander_lab.studio.table_spec import TableSpec
from commander_lab.studio.web import create_app
from tests.unit.test_studio_card_outcomes import DECK, _hash, _seats, _simple_frames, _write_log
from tests.unit.test_studio_experiments import _cards, _seed

pytestmark = pytest.mark.usefixtures("fixed_bridge_jar_for_the_experiment_start_gate")

HEADERS = {"X-Studio": "1"}
PODS = tuple(launch.POD_PRESETS)


# -- pod presets for n - 1 opponents ----------------------------------------------------------


@pytest.mark.parametrize("pod", PODS)
def test_pod_presets_name_five_distinct_existing_opponents_and_keep_the_four_seat_table(
    pod: str,
) -> None:
    by_id = {deck_id for deck_id, *_rest in launch._precons()}
    five = launch.pod_opponent_ids(pod, 5)
    assert len(five) == len(set(five)) == 5
    assert set(five) <= by_id  # every named deck exists in the repository
    # the four-seat table is the old preset, unchanged, and a smaller table is its prefix
    assert launch.pod_opponent_ids(pod, 3) == launch.POD_PRESETS[pod]
    for count in range(1, 6):
        assert launch.pod_opponent_ids(pod, count) == five[:count]
    assert five[:3] == launch.POD_PRESETS[pod]


def test_pod_preset_with_too_few_decks_is_an_honest_error_never_a_fill_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(launch, "POD_PRESET_EXTRA_OPPONENTS", {})
    assert len(launch.pod_opponent_ids("precon", 3)) == 3
    with pytest.raises(ValueError, match=r"nennt nur 3 Decks.*braucht 4.*nichts aufgefüllt"):
        launch.pod_opponent_ids("precon", 4)
    with pytest.raises(ValueError, match="braucht 5"):
        launch.pod_opponent_ids("precon", 5)
    with pytest.raises(ValueError, match="Unbekannter Gegnertisch"):
        launch.pod_opponent_ids("no-such-pod", 2)
    for bad in (0, 8):  # the engine seats 2 to 8 since #1672
        with pytest.raises(ValueError, match="1 to 7 opponents"):
            launch.pod_opponent_ids("precon", bad)


# -- the rotation plan -------------------------------------------------------------------------


@pytest.mark.parametrize("seats", [5, 6])
def test_a_block_is_n_squared_pairs_and_plays_every_start_and_tested_seat_once(
    seats: int,
) -> None:
    plan = paired_series.rotation_plan(seats, seats * seats, first_seed=2000)
    assert plan["tested_seats"] == list(range(seats))
    assert plan["seeds_planned"] == seats
    assert plan["pairs_per_block"] == plan["games_per_arm_per_block"] == seats * seats
    assert plan["max_games"] == 2 * seats * seats
    assert plan["rotation_complete"] is True and plan["remainder_pairs"] == 0
    assert plan["full_blocks"] == 1
    assert (plan["cells_total"], plan["cells_missing"]) == (seats * seats, 0)
    assert plan["cells_min_pairs"] == plan["cells_max_pairs"] == 1
    two = paired_series.rotation_plan(seats, 2 * seats * seats, first_seed=7)
    assert two["full_blocks"] == 2 and two["cells_min_pairs"] == two["cells_max_pairs"] == 2


def test_a_budget_that_is_no_whole_block_says_the_rotation_is_incomplete() -> None:
    short = paired_series.rotation_plan(5, 20)
    assert short["rotation_complete"] is False
    assert (short["full_blocks"], short["remainder_pairs"]) == (0, 20)
    assert short["cells_missing"] == 5 and short["cells_min_pairs"] == 0  # start seat 4 never
    six = paired_series.rotation_plan(6, 40)  # a budget the page offers today
    assert (six["seeds_planned"], six["full_blocks"], six["remainder_pairs"]) == (7, 1, 4)
    assert six["rotation_complete"] is False and six["cells_missing"] == 0
    assert six["cells_min_pairs"] == 1 and six["cells_max_pairs"] == 2
    fixed = paired_series.rotation_plan(5, 5, rotate_seats=False)
    assert fixed["tested_seats"] == [0] and fixed["block_complete"] is True
    assert fixed["rotation_complete"] is False  # a fixed test seat is no rotation (#2226)
    for bad in (1, 9):  # 2 to 8 seats since #1672
        with pytest.raises(ValueError, match="Tischgröße"):
            paired_series.rotation_plan(bad, 10)


# -- duration: measured for four seats only ---------------------------------------------------


def test_duration_is_unknown_where_no_throughput_is_measured_and_never_zero() -> None:
    four = paired_series.estimate_series_duration(40, table_size=4)
    assert four["duration_known"] is True and four["minimum_minutes"] == 8.9
    assert four["measured_table_seats"] == 4 and four["measured_games"] is None
    # five and six seats are a rough orientation since #1661 part B (test_seats56_evaluation.py)
    for seats in (2, 3):
        est = paired_series.estimate_series_duration(25, seats_per_seed=seats, table_size=seats)
        assert est["duration_known"] is False
        for key in ("minimum_seconds", "minimum_minutes", "estimated_seconds", "estimated_minutes"):
            assert est[key] is None, key
        assert est["minimum_is_lower_bound"] is False
        assert est["max_games"] == 50 and est["table_size"] == seats
        basis = str(est["basis"])
        assert basis.startswith("unbekannt (UNKNOWN)") and f"{seats} Sitzen" in basis
        assert "n = 0 Partien" in basis and "#1251" in basis and "bis zu 50 (25 je Arm)" in basis
    # the call without a table keeps naming the measured table, as before
    assert paired_series.estimate_series_duration(20)["duration_known"] is True


# -- the two seat locks; the plan route plans with either state ---------------------------------


def test_the_shipped_locks_release_simulate_to_eight_and_play_to_six() -> None:
    """The one place that names the shipped values: E16 (#1661) released five and six seats for
    both paths, E18 (#1672) seven and eight seats for SIMULATE only."""
    assert (launch.MIN_SEATS, launch.MAX_RELEASED_SEATS, launch.MAX_SEATS) == (2, 8, 8)
    assert launch.MAX_RELEASED_PLAY_SEATS == 6
    for play in (False, True):  # both paths seat five and six players
        assert launch.validate_released_seat_count(4, play=play) == 5
        assert launch.validate_released_seat_count(5, play=play) == 6
        with pytest.raises(ValueError, match="1 to 7 opponents"):
            launch.validate_released_seat_count(8, play=play, allow_unreleased_seats=True)
    assert launch.validate_released_seat_count(6) == 7  # SIMULATE seats seven and eight
    assert launch.validate_released_seat_count(7) == 8
    for opponents in (6, 7):  # PLAY does not
        with pytest.raises(ValueError, match=f"tables of {opponents + 1} seats are locked"):
            launch.validate_released_seat_count(opponents, play=True)


def test_the_simulate_lock_and_the_switch_still_work_when_the_lock_is_set_back_to_four(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)
    with pytest.raises(ValueError, match="tables of 5 seats are locked"):
        launch.validate_released_seat_count(4)
    with pytest.raises(ValueError, match="tables of 6 seats are locked"):
        launch.validate_released_seat_count(5)
    assert launch.validate_released_seat_count(3) == 4
    assert launch.validate_released_seat_count(5, allow_unreleased_seats=True) == 6


@pytest.fixture
def lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """A Studio with a chulane-b2 base and variant; the paired series plays with a test bridge
    that answers N-seat exposures and records every game asked for."""
    store = StudioStore.open(tmp_path)
    try:
        _seed(store)
    finally:
        store.close()
    monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *a, **k: None)
    calls: list[tuple[str, int, int]] = []
    manager = paired_series.paired_series_manager
    original = manager.start_series

    def player(
        table: int,
        base_id: str,
        variant_id: str,
        opponents: list[str] | None = None,
    ) -> paired_comparison.PairPlayer:
        # The real planned pod (#2226): opponent seats name the planned decks
        # in the pod_decks rotation, never foreign stand-in ids.
        pod = (
            opponents
            if opponents is not None
            else list(launch.pod_opponent_ids("precon", table - 1))
        )

        def play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
            calls.append((arm, seed, seat))
            deck_id = base_id if arm == "base" else variant_id
            winners = [seat] if arm == "variant" else [(seat + 1) % table]
            order = [deck_id, *pod]
            rows = [
                {
                    "seat": s,
                    "deck_id": order[(s - seat) % table],
                    "win_credit": 1.0 if s in winners else 0.0,
                    "first_hand": [],
                    "seen_by_turn_3": [],
                }
                for s in range(table)
            ]
            return {
                "exposure": {
                    "game_id": f"t1702-{arm}-{seed}-{seat}",
                    "seed": seed,
                    "engine_commit": "5bd29ab6f318",
                    "pilot": "GenericCommanderPilot 1.0.0",
                    "decision_policy": "xmage-full-game-policy-1.0.0",
                    "winner_seats": winners,
                    "seats": rows,
                },
                "failure_class": None,
            }

        return play

    def start(*args: object, **kwargs: object) -> paired_series.PairedSeriesJob:
        base = str(kwargs["base_revision_id"]).split("@", 1)[0]
        ids = kwargs.get("opponent_ids")
        table = int(str(kwargs.get("table_size") or (len(ids) + 1 if isinstance(ids, list) else 4)))
        if isinstance(ids, list):
            # Opponent deck ids as start_series seats them: a revision ref seats
            # its deck, disambiguated with --opp<index> on a collision.
            taken = {f"{base}--base", f"{base}--variant"}
            opponents = []
            for index, oid in enumerate(ids):
                oid = str(oid)
                if "@" in oid or oid.startswith("repo:"):
                    did = oid.split("@", 1)[0] if "@" in oid else f"repo-{oid[5:]}"
                    if did in taken:
                        did = f"{did}--opp{index}"
                    taken.add(did)
                else:
                    did = oid
                opponents.append(did)
        else:
            opponents = list(launch.pod_opponent_ids(str(kwargs.get("pod") or "precon"), table - 1))
        kwargs["play_override"] = player(table, f"{base}--base", f"{base}--variant", opponents)
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(manager, "start_series", start)
    client = TestClient(create_app(tmp_path))
    revs: dict[str, str] = {}
    for name, forests, parent in (("base", 40, None), ("variant", 38, "base")):
        res = client.post(
            "/api/decks/chulane-b2/revisions",
            headers=HEADERS,
            json={
                "cards": _cards(forests),
                "note": name,
                "branch": "main" if parent is None else name,
                **({"parent_revision_id": revs[parent]} if parent else {}),
            },
        )
        assert res.status_code == 200, res.text
        revs[name] = res.json()["revision_id"]
    return {"client": client, "folder": tmp_path, "revs": revs, "calls": calls, "player": player}


def _body(lab: dict[str, object], **over: object) -> dict[str, object]:
    revs = lab["revs"]
    assert isinstance(revs, dict)
    body: dict[str, object] = {
        "base_revision_id": revs["base"],
        "variant_revision_id": revs["variant"],
        "pod": "precon",
        "base_seed": 2000,
        "look_every_pairs": 100,
    }
    body.update(over)
    return body


def _post(lab: dict[str, object], **over: object) -> object:
    client = lab["client"]
    assert isinstance(client, TestClient)
    return client.post("/api/simulations/paired", headers=HEADERS, json=_body(lab, **over))


def _finished(lab: dict[str, object], series_id: str) -> dict[str, object]:
    folder = Path(str(lab["folder"]))
    path = folder / "games" / f"{series_id}.paired.json"
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw.get("status") in {"completed", "failed", "cancelled"}:
                assert raw["status"] == "completed", raw.get("error")
                # the record is written before the job's own status flips: a resume right
                # now would still find the series running
                job = paired_series.paired_series_manager.get_job(series_id)
                if job is None or job.status not in {"pending", "running"}:
                    return raw
        time.sleep(0.05)
    pytest.fail(f"series {series_id} did not finish")


@pytest.mark.parametrize("seats", [5, 6])
def test_studio_refuses_a_five_or_six_seat_series_and_writes_nothing_while_the_lock_is_four(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, seats: int
) -> None:
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the lock, set back in memory
    for over in (
        {"table_size": seats, "budget_pairs": seats * seats},  # a pod preset sized to the table
        {"opponent_ids": list(launch.pod_opponent_ids("precon", seats - 1))},
        {"table_size": seats, "opponent_ids": list(launch.pod_opponent_ids("precon", seats - 1))},
    ):
        res = _post(lab, **over)
        assert res.status_code == 422, res.text  # type: ignore[attr-defined]
        assert f"tables of {seats} seats are locked" in res.json()["detail"]  # type: ignore[attr-defined]
    assert lab["calls"] == []
    assert not list((Path(str(lab["folder"])) / "games").glob("*.paired.json"))


def test_series_start_checks_the_table_size_against_the_opponents(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    res = _post(lab, table_size=5, opponent_ids=list(launch.pod_opponent_ids("precon", 3)))
    assert res.status_code == 422  # type: ignore[attr-defined]
    assert "braucht 4 Gegner, angegeben sind 3" in res.json()["detail"]  # type: ignore[attr-defined]
    monkeypatch.setattr(launch, "POD_PRESET_EXTRA_OPPONENTS", {})  # a preset too short for 5 seats
    res = _post(lab, table_size=5, budget_pairs=25)
    assert res.status_code == 422  # type: ignore[attr-defined]
    assert "nichts aufgefüllt" in res.json()["detail"]  # type: ignore[attr-defined]
    assert lab["calls"] == []
    assert not list((Path(str(lab["folder"])) / "games").glob("*.paired.json"))


@pytest.mark.parametrize("seats", [5, 6])
def test_the_pool_path_refuses_a_table_without_a_wall_limit_before_it_writes_anything(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, tmp_path: Path, seats: int
) -> None:
    """5- and 6-seat tables now carry conservative wall-clock limits and pass pool preflight;
    seat counts without a wall limit (e.g. 1 or 9) are still refused before writing anything."""
    import types

    from commander_lab.studio import launch as studio_launch
    from commander_lab.studio.game_pool import SERIES_POOL_ENV

    manager = paired_series.paired_series_manager
    monkeypatch.setattr(
        manager,
        "start_series",
        types.MethodType(paired_series.PairedSeriesManager.start_series, manager),
    )
    monkeypatch.delenv("COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD", raising=False)
    monkeypatch.delenv("ENGINE_START_COMMAND", raising=False)
    monkeypatch.setattr(studio_launch, "engine_command", lambda *_a, **_kw: None)
    monkeypatch.setattr(studio_launch, "series_engine", lambda *_a, **_kw: None)
    folder = Path(str(lab["folder"]))
    before = {p for p in folder.rglob("*") if p.is_file()}
    monkeypatch.setenv(SERIES_POOL_ENV, "1")
    # 5 and 6 seats pass the wall-limit preflight cleanly; only missing engine stops the route here
    paired_series._preflight_pool_wall_limit(seats - 1)
    res = _post(lab, table_size=seats, budget_pairs=seats * seats)
    assert res.status_code == 409, res.text  # type: ignore[attr-defined]
    assert "keine Wandzeit-Grenze" not in res.text  # type: ignore[attr-defined]
    after = {p for p in folder.rglob("*") if p.is_file()}
    assert not [
        p
        for p in after - before
        if "paired" in p.name or "manifest" in p.name or "paired_decks" in str(p)
    ]
    assert lab["calls"] == []
    # Unsupported seat count (9 seats = 8 opponents) still fails closed when pool is forced on
    with pytest.raises(ValueError, match="keine Wandzeit-Grenze für 9 Sitze"):
        paired_series._preflight_pool_wall_limit(8)
    monkeypatch.setenv(SERIES_POOL_ENV, "0")
    paired_series._preflight_pool_wall_limit(8)
    monkeypatch.delenv(SERIES_POOL_ENV, raising=False)
    paired_series._preflight_pool_wall_limit(8)
    paired_series._preflight_pool_wall_limit(seats - 1)
    paired_series._preflight_pool_wall_limit(3)


def test_the_pool_preflight_does_not_judge_an_unknown_pod_as_a_table_of_one_seat(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pool on, no table size, an unknown pod: the pre-flight stays out of it (it has no table to
    count), so the answer is whatever the start says next, never "keine Wandzeit-Grenze für 1 Sitze"
    (review of #1743). In this folder that is the missing engine; with an engine it is the pod's own
    refusal."""
    import types

    from commander_lab.studio.game_pool import SERIES_POOL_ENV

    manager = paired_series.paired_series_manager
    monkeypatch.setattr(
        manager,
        "start_series",
        types.MethodType(paired_series.PairedSeriesManager.start_series, manager),
    )
    monkeypatch.setenv(SERIES_POOL_ENV, "1")
    res = _post(lab, pod="no-such-pod")
    assert "Wandzeit" not in res.text and "1 Sitze" not in res.text  # type: ignore[attr-defined]
    assert res.status_code in (409, 422), res.text  # type: ignore[attr-defined]


@pytest.mark.parametrize("seats", [5, 6])
def test_the_pool_player_refuses_a_table_without_a_wall_limit_before_its_manifest(
    tmp_path: Path, seats: int
) -> None:
    """``parallel_window_player`` with the pool on succeeds for 5 and 6 seats (which now have
    wall limits) and refuses an out-of-range seat count (9 seats) before writing any manifest."""
    from types import SimpleNamespace

    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"jar")
    ids = [f"opp-{n}" for n in range(seats - 1)]
    kwargs: dict[str, object] = {
        "series_id": "pf",
        "base_deck": SimpleNamespace(
            deck_id="base", commander_names=("Chulane",), mainboard=(), sideboard=()
        ),
        "variant_deck": SimpleNamespace(
            deck_id="variant", commander_names=("Chulane",), mainboard=(), sideboard=()
        ),
        "opponents": [SimpleNamespace(deck_id=i) for i in ids],
        "paths_by_deck_id": {d: tmp_path / "x.json" for d in ("base", "variant", *ids)},
        "seeds": [1],
        "tested_seats": [0],
        "budget_pairs": 1,
        "look_every_pairs": 1,
        "workers": 1,
        "games_per_jvm": 6,
        "command": ("java", "-jar", str(jar), "full-game"),
    }
    (tmp_path / "x.json").write_text("{}", encoding="utf-8")
    assert callable(paired_comparison.parallel_window_player(tmp_path, series_pool=False, **kwargs))  # type: ignore[arg-type]
    # An unsupported 9-seat table with pool forced on still fails closed before writing any manifest
    bad_dir = tmp_path / f"bad-{seats}"
    bad_dir.mkdir()
    bad_jar = bad_dir / "bridge.jar"
    bad_jar.write_bytes(b"jar")
    bad_ids = [f"opp-{n}" for n in range(8)]
    bad_kwargs = {
        **kwargs,
        "opponents": [SimpleNamespace(deck_id=i) for i in bad_ids],
        "paths_by_deck_id": {d: bad_dir / "x.json" for d in ("base", "variant", *bad_ids)},
        "command": ("java", "-jar", str(bad_jar), "full-game"),
    }
    before = {p for p in bad_dir.rglob("*")}
    with pytest.raises(ValueError, match="keine Wandzeit-Grenze für 9 Sitze"):
        paired_comparison.parallel_window_player(bad_dir, series_pool=True, **bad_kwargs)  # type: ignore[arg-type]
    assert {p for p in bad_dir.rglob("*")} == before  # no manifest, no journal


@pytest.mark.parametrize("seats", [5, 6])
def test_under_the_shipped_lock_the_series_route_plans_and_plays_whole_blocks(
    lab: dict[str, object], seats: int
) -> None:
    block = seats * seats
    res = _post(lab, table_size=seats, budget_pairs=block)
    assert res.status_code == 200, res.text  # type: ignore[attr-defined]
    job = _finished(lab, res.json()["series_id"])  # type: ignore[attr-defined]
    # the table: the pod preset's first seats - 1 opponents, recorded by id (a resume plays them)
    assert job["opponent_ids"] == list(launch.pod_opponent_ids("precon", seats - 1))
    assert len(job["opponent_deck_ids"]) == seats - 1  # type: ignore[arg-type]
    assert job["seed_plan"]["player_count"] == seats  # type: ignore[index]
    assert job["seed_plan"]["seeds_planned"] == seats  # type: ignore[index]
    assert job["tested_seats"] == list(range(seats))
    assert job["seed_plan"]["first_seed"] == 2000  # type: ignore[index]
    assert job["seed_plan"]["last_seed"] == 2000 + seats - 1  # type: ignore[index]
    # every planned game was asked for: both arms, every (starting seat, tested seat) once
    calls = lab["calls"]
    assert isinstance(calls, list) and len(calls) == 2 * block
    for arm in ("base", "variant"):
        cells = Counter((seed % seats, seat) for a, seed, seat in calls if a == arm)
        assert set(cells) == {(s, t) for s in range(seats) for t in range(seats)}
        assert set(cells.values()) == {1}
    result = job["result"]
    assert isinstance(result, dict)
    assert result["pairs_completed"] == block and result["pairs_censored"] == 0
    assert result["data_class"] == "SIMULATED_RESULT"
    assert job["games_played"] == 2 * block and job["games_planned_max"] == 2 * block
    # duration (#1661 part B): a rough orientation from table A, never a floor
    estimate = job["estimate"]
    assert isinstance(estimate, dict)
    assert estimate["duration_kind"] == "rough_orientation" and estimate["minimum_minutes"] is None
    assert estimate["minimum_is_lower_bound"] is False
    assert estimate["table_size"] == seats and estimate["max_games"] == 2 * block


def test_series_without_a_table_size_keeps_the_four_seat_preset(
    lab: dict[str, object],
) -> None:
    res = _post(lab, budget_pairs=16)
    assert res.status_code == 200, res.text  # type: ignore[attr-defined]
    job = _finished(lab, res.json()["series_id"])  # type: ignore[attr-defined]
    assert job["opponent_ids"] is None  # as before: the preset is named by its pod
    assert job["seed_plan"]["player_count"] == 4  # type: ignore[index]
    assert job["tested_seats"] == [0, 1, 2, 3]
    assert job["estimate"]["duration_known"] is True  # type: ignore[index]


def test_a_series_started_by_manager_with_the_switch_plays_five_seats(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The existing opt-in (``allow_unreleased_seats``) reaches the opponents' deck files too."""
    client = lab["client"]
    revs = lab["revs"]
    assert isinstance(client, TestClient) and isinstance(revs, dict)
    store = StudioStore.open(Path(str(lab["folder"])))
    try:
        job = paired_series.paired_series_manager.start_series(
            store,
            Path(str(lab["folder"])),
            base_revision_id=revs["base"],
            variant_revision_id=revs["variant"],
            pod="precon",
            table_size=5,
            budget_pairs=25,
            look_every_pairs=100,
            allow_unreleased_seats=True,
        )
        assert job.tested_seats == [0, 1, 2, 3, 4] and len(job.seeds) == 5
    finally:
        store.close()
    done = _finished(lab, job.series_id)
    assert done["seed_plan"]["player_count"] == 5  # type: ignore[index]


def _stored_locked_table_series(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, seats: int
) -> str:
    """A series of ``seats`` seats with two Studio deck states among its opponents, started with
    the lock at six, then marked interrupted so that it can be resumed."""
    revs = lab["revs"]
    assert isinstance(revs, dict)
    precons = list(launch.pod_opponent_ids("precon", seats - 1))[: seats - 3]
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 6)  # explicit, whatever the shipped value
    res = _post(
        lab,
        table_size=seats,
        budget_pairs=seats * seats,
        opponent_ids=[revs["base"], revs["variant"], *precons],
    )
    assert res.status_code == 200, res.text  # type: ignore[attr-defined]
    series_id = str(res.json()["series_id"])  # type: ignore[attr-defined]
    _finished(lab, series_id)
    path = Path(str(lab["folder"])) / "games" / f"{series_id}.paired.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["seed_plan"]["player_count"] == seats and len(raw["opponent_ids"]) == seats - 1
    raw["status"] = "interrupted"
    path.write_text(json.dumps(raw), encoding="utf-8")
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the lock, set back in memory
    return series_id


@pytest.mark.parametrize("seats", [5, 6])
def test_resume_refuses_a_stored_five_or_six_seat_table_and_plays_nothing_while_the_lock_is_four(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, seats: int
) -> None:
    """The review of #1708: a resume read the table size from the stored opponents and never
    asked the lock. Studio deck states among the opponents slipped past the precon resolver."""
    series_id = _stored_locked_table_series(lab, monkeypatch, seats)
    calls = lab["calls"]
    assert isinstance(calls, list)
    played = len(calls)
    client = lab["client"]
    assert isinstance(client, TestClient)
    res = client.post(f"/api/simulations/paired/{series_id}/resume", headers=HEADERS)
    assert res.status_code == 422, res.text
    assert f"tables of {seats} seats are locked" in res.json()["detail"]  # as on a start
    with pytest.raises(ValueError, match=f"tables of {seats} seats are locked"):
        paired_series.paired_series_manager.resume_series(
            Path(str(lab["folder"])),
            series_id,
            play_override=lambda *a, **k: {},  # type: ignore[arg-type,return-value]
        )
    assert len(calls) == played  # no game was asked for
    path = Path(str(lab["folder"])) / "games" / f"{series_id}.paired.json"
    assert json.loads(path.read_text(encoding="utf-8"))["status"] == "interrupted"


@pytest.mark.parametrize("seats", [5, 6])
def test_resume_of_a_stored_five_or_six_seat_table_runs_with_the_lock_at_six(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, seats: int
) -> None:
    series_id = _stored_locked_table_series(lab, monkeypatch, seats)
    revs = lab["revs"]
    player = lab["player"]
    assert isinstance(revs, dict) and callable(player)
    base = str(revs["base"]).split("@", 1)[0]
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 6)  # explicit, whatever the shipped value
    # The stored table's opponent deck ids: the two deck states (the second
    # disambiguated) and the precons, as _stored_locked_table_series seated them.
    opponents = [
        base,
        f"{base}--opp1",
        *list(launch.pod_opponent_ids("precon", seats - 1))[: seats - 3],
    ]
    job = paired_series.paired_series_manager.resume_series(
        Path(str(lab["folder"])),
        series_id,
        play_override=player(seats, f"{base}--base", f"{base}--variant", opponents),
    )
    assert len(job.opponents) == seats - 1
    done = _finished(lab, series_id)
    assert done["seed_plan"]["player_count"] == seats  # type: ignore[index]


@pytest.mark.parametrize(
    ("seats", "lock"), [(4, 4), (5, 4), (6, 4), (4, 6), (5, 6), (6, 6)]
)  # lock 4 = the old state set back in memory, lock 6 = the shipped state
def test_the_plan_route_plans_a_table_and_says_whether_the_lock_lets_it_start(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, seats: int, lock: int
) -> None:
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", lock)
    released = seats <= lock
    client = lab["client"]
    assert isinstance(client, TestClient)
    block = seats * seats
    res = client.get(
        f"/api/simulations/paired-plan?budget_pairs={block}&table_size={seats}", headers=HEADERS
    )
    assert res.status_code == 200, res.text
    plan = res.json()
    assert plan["assumptions"]["seats_per_seed"] == seats  # the table size reaches the plan
    assert plan["assumptions"]["degrees_of_freedom"] == seats - 1
    table = plan["table"]
    assert table["table_size"] == seats and table["tested_seats"] == list(range(seats))
    assert table["rotation_complete"] is True and table["pairs_per_block"] == block
    assert table["released"] is released and table["max_released_seats"] == lock
    if released:
        assert table["locked_text"] is None
    else:
        assert "nicht freigegeben" in table["locked_text"]
        assert "Das Studio startet 2 bis 4 Sitze" in table["locked_text"]
    effort = table["effort"]
    # duration known at 4 (floor) and, since #1661 part B, at 5 and 6 (orientation, never a floor)
    assert effort["max_games"] == 2 * block and effort["duration_known"] is True
    assert (effort["minimum_minutes"] is not None) is (seats == 4)
    assert "planning" not in effort
    # a fixed seat plays one seat per seed
    fixed = client.get(
        f"/api/simulations/paired-plan?budget_pairs=10&table_size={seats}&rotate_seats=false",
        headers=HEADERS,
    ).json()
    assert fixed["assumptions"]["seats_per_seed"] == 1 and fixed["table"]["tested_seats"] == [0]
    # without a table size the plan is the old one
    old = client.get("/api/simulations/paired-plan?budget_pairs=40", headers=HEADERS).json()
    assert "table" not in old and old["assumptions"]["seats_per_seed"] == 4
    assert (
        client.get(
            "/api/simulations/paired-plan?budget_pairs=10&table_size=9", headers=HEADERS
        ).status_code
        == 422
    )


@pytest.mark.parametrize("seats", [2, 4, 5, 6])
def test_the_plan_route_names_the_opponents_of_the_pod_for_the_table(
    lab: dict[str, object], seats: int
) -> None:
    client = lab["client"]
    assert isinstance(client, TestClient)
    res = client.get(
        f"/api/simulations/paired-plan?budget_pairs=25&table_size={seats}&pod=precon",
        headers=HEADERS,
    )
    assert res.status_code == 200, res.text
    opponents = res.json()["table"]["opponent_ids"]
    assert opponents == list(launch.pod_opponent_ids("precon", seats - 1))
    assert len(opponents) == seats - 1 and len(set(opponents)) == seats - 1
    # without a pod the plan names no opponents (nothing invented)
    plain = client.get(
        f"/api/simulations/paired-plan?budget_pairs=25&table_size={seats}", headers=HEADERS
    ).json()
    assert "opponent_ids" not in plain["table"]


def test_the_plan_route_pod_errors_are_a_422_with_the_reason(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = lab["client"]
    assert isinstance(client, TestClient)
    unknown = client.get(
        "/api/simulations/paired-plan?budget_pairs=25&table_size=5&pod=no-such-pod",
        headers=HEADERS,
    )
    assert unknown.status_code == 422 and "Unbekannter Gegnertisch" in unknown.text
    no_size = client.get("/api/simulations/paired-plan?budget_pairs=25&pod=precon", headers=HEADERS)
    assert no_size.status_code == 422 and "table_size" in no_size.text
    # too few decks in the pod: honest error, no fill-up
    monkeypatch.setattr(launch, "POD_PRESET_EXTRA_OPPONENTS", {})
    short = client.get(
        "/api/simulations/paired-plan?budget_pairs=25&table_size=5&pod=precon", headers=HEADERS
    )
    assert short.status_code == 422
    assert "nennt nur 3 Decks" in short.text and "nichts aufgefüllt" in short.text
    ok = client.get(
        "/api/simulations/paired-plan?budget_pairs=16&table_size=4&pod=precon", headers=HEADERS
    )
    assert ok.status_code == 200 and len(ok.json()["table"]["opponent_ids"]) == 3


def test_the_plan_route_reads_the_lock_at_call_time(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = lab["client"]
    assert isinstance(client, TestClient)
    for lock in (4, 5, 6):
        monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", lock)
        table = client.get(
            "/api/simulations/paired-plan?budget_pairs=25&table_size=5", headers=HEADERS
        ).json()["table"]
        assert table["released"] is (lock >= 5) and table["max_released_seats"] == lock


# -- TableSpec carries the seat count; an experiment plans the whole rotation -----------------


def test_table_spec_carries_five_and_six_seats_unless_the_lock_is_set_back_to_four(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opponents = list(launch.pod_opponent_ids("precon", 5))
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the old state, set back in memory
    for seats in (5, 6):
        with pytest.raises(ValidationError, match="locked"):
            TableSpec(seats=seats, opponents=opponents[: seats - 1])
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 6)  # the E16 state (eight since E18)
    for seats in (5, 6):
        spec = TableSpec(seats=seats, opponents=opponents[: seats - 1])
        assert spec.tested_seats() == list(range(seats))
        assert spec.canonical()["seats"] == seats
    with pytest.raises(ValidationError, match="braucht 5 Gegner"):
        TableSpec(seats=6, opponents=opponents[:4])
    with pytest.raises(ValidationError):
        TableSpec(seats=7, opponents=opponents)


@pytest.mark.parametrize(
    ("seats", "purpose", "mode"),
    [(5, "exploration", "explore"), (6, "exploration", "explore"), (6, "control", "decide")],
)
def test_an_experiment_plan_at_five_and_six_seats_plans_the_rotation_and_starts_the_series(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, seats: int, purpose: str, mode: str
) -> None:
    client = lab["client"]
    revs = lab["revs"]
    assert isinstance(client, TestClient) and isinstance(revs, dict)
    plan = {
        "schema": "studio-experiment-plan-1",
        "question": "38 statt 40 Wälder",
        "question_kind": "axis",
        "deck_id": "chulane-b2",
        "base": {"revision_id": revs["base"]},
        "variants": [{"revision_id": revs["variant"]}],
        "table": {"seats": seats, "opponents": list(launch.pod_opponent_ids("precon", seats - 1))},
        "purpose": purpose,
        "run_mode": mode,
        "budget_pairs": seats * seats,
        "look_every_pairs": 100,
        "first_seed": 300,
    }
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the old state, set back in memory
    locked = client.post("/api/experiments", headers=HEADERS, json={"plan": plan})
    assert locked.status_code == 422 and "locked" in locked.text  # the lock holds
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 6)  # the E16 state (eight since E18)
    res = client.post("/api/experiments", headers=HEADERS, json={"plan": plan})
    assert res.status_code == 200, res.text
    started = res.json()
    assert started["tested_seats"] == list(range(seats))
    assert started["seeds"]["count"] == seats and started["seeds"]["last"] == 300 + seats - 1
    assert started["seeds"]["starting_seat_rule"] == "seed % seats"
    job = _finished(lab, started["series_id"])
    seed_plan = job["seed_plan"]
    assert isinstance(seed_plan, dict)
    assert seed_plan["player_count"] == seats
    assert seed_plan["run_mode"] == mode
    assert seed_plan["purpose"] == purpose
    assert seed_plan["stop_rule"] == "obf_looks"
    assert job["look_every_pairs"] == 100
    assert job["tested_seats"] == list(range(seats))
    assert job["experiment"]["plan_sha"] == started["plan_sha"]  # type: ignore[index]
    assert len(lab["calls"]) == 2 * seats * seats  # type: ignore[arg-type]

    folder = lab["folder"]
    assert isinstance(folder, Path)
    path = folder / "games" / f"{started['series_id']}.paired.json"
    seed_plan.pop("run_mode")
    seed_plan.pop("stop_rule")
    result = job["result"]
    assert isinstance(result, dict)
    result["decision_ci_pp"] = [10.0, 90.0]
    result["decision_level_pct"] = 96.0
    path.write_text(json.dumps(job), encoding="utf-8")
    fresh = paired_series.PairedSeriesManager()
    prior = fresh.list_series(folder)[0]["seed_plan"]
    assert isinstance(prior, dict)
    assert prior["run_mode"] == mode
    assert prior["stop_rule"] == "obf_looks"
    indexed = client.get("/api/decks/chulane-b2/series", headers=HEADERS)
    assert indexed.status_code == 200
    entries = indexed.json()["series"]
    recovered = next(item for item in entries if item["series_id"] == started["series_id"])
    assert recovered["run_mode"] == mode
    assert recovered["counts_as_result"] is True
    assert recovered["decision_ci_pp"] == ([10.0, 90.0] if mode == "decide" else None)
    assert recovered["decision_level_pct"] == (96.0 if mode == "decide" else None)
    # A linked plan with a mismatched fingerprint cannot explain this older series.
    assert isinstance(job["experiment"], dict)
    job["experiment"]["plan_sha"] = "0" * 64
    path.write_text(json.dumps(job), encoding="utf-8")
    invalid = fresh.list_series(folder)[0]["seed_plan"]
    assert isinstance(invalid, dict) and "run_mode" not in invalid
    invalid_indexed = client.get("/api/decks/chulane-b2/series", headers=HEADERS)
    assert invalid_indexed.status_code == 200
    invalid_entry = next(
        item
        for item in invalid_indexed.json()["series"]
        if item["series_id"] == started["series_id"]
    )
    assert invalid_entry["run_mode"] is None
    assert invalid_entry["counts_as_result"] is False
    assert invalid_entry["decision_ci_pp"] is None


# -- results: the table size is its own stratum -----------------------------------------------


def test_five_and_six_seat_games_of_one_stand_land_in_their_own_strata(tmp_path: Path) -> None:
    """Acceptance #1702 item 5: 4-, 5- and 6-seat logs of one deck state give three strata,
    never one sum (the layer exists since #1693/#1700; this holds it for the locked sizes)."""
    games = tmp_path / "games"
    for size in (4, 5, 6):
        for n in range(size):  # 4, 5 and 6 games: every stratum has its own n
            _write_log(
                games,
                f"t{size}-{n}",
                _simple_frames(["Sol Ring"] if n == 0 else ["Forest"]),
                winners=(0,) if n % 2 == 0 else (1,),
                seed=size * 10 + n,
                extra_seats=_seats(size - 2),
            )
    table = outcomes_for_folder(games, deck_id=DECK, min_exposed=1)
    assert table["strata"] == 3
    by_size = {s["table_size"]: s for s in table["stands"]}
    assert set(by_size) == {4, 5, 6}
    assert {k: v["games_total"] for k, v in by_size.items()} == {4: 4, 5: 5, 6: 6}
    assert all(s["deck_hash"] == _hash(DECK) for s in table["stands"])
    assert {k: len(v["pods"][0]["opponents"]) for k, v in by_size.items()} == {4: 3, 5: 4, 6: 5}
    assert table["status"] == "NOT_POOLED" and table["cards"] == []
    assert table["pooling"].get("differing_axis") == "table_size"
    assert table["games_total"] == 15


# -- the series dialog (paired.js) under node with a DOM stand-in -----------------------------
# The page's lock line is eight (shipped since #1672); a test of the lock sets it back to four in memory, together
# with the server's lock. No browser.

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"

_PAIRED_HARNESS = r"""
const StudioUI = {
  num: (v, d = 0) => Number(v).toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d }),
  numFlex: (v, d = 0) => Number(v).toLocaleString('de-DE', { maximumFractionDigits: d }),
};
function loadPaired(lockAtFour) {
  let src = fs.readFileSync('paired.js', 'utf8');
  if (lockAtFour) {
    const shipped = 'const PAIRED_RELEASED_SEATS = 8;';
    if (!src.includes(shipped)) throw new Error('lock line changed');
    src = src.replace(shipped, 'const PAIRED_RELEASED_SEATS = 4;');
  }
  return new Function('document', 'StudioUI', src + '\n;return {renderPairedComparisonSection, estimatePairedText, renderPairedMonitor, pairedMonitorTableText, pairedTableOptions, pairedBudgetOptions, pairedGuardParts, pairedLockNote};')(document, StudioUI);
}
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key === 'dataset') Object.assign(el.dataset, value);
    else if (key in el && key !== 'list') el[key] = value;
    else el.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  // a browser select shows its first option until another is chosen; the stand-in does the same
  if (tag === 'select' && !el.value) {
    const first = el.children.find((c) => c.tagName === 'OPTION');
    if (first) el.value = first.value || first.attrs.value || '';
  }
  return el;
}
const flush = () => new Promise((r) => setImmediate(r));
function mount(lockAtFour, plans, failing, history, startSeries) {
  const paired = loadPaired(lockAtFour);
  const body = new El('div');
  const calls = [], toasts = [], startErrors = [], accepted = [], polled = [];
  let renderToken = 0;
  const deps = {
    h, token: () => renderToken, isCurrent: (t) => t === renderToken, toast: (t) => toasts.push(t),
    fail: (e, asText) => { if (!asText) startErrors.push(e.message); return e.message; },
    api: async (path, method, payload) => {
      calls.push({ path, method: method || 'GET', payload });
      if (method === 'POST') return startSeries ? startSeries() : { series_id: 'paired-x' };
      if (path.startsWith('/api/simulations/paired-plan?')) {
        if (failing && path.includes(failing.match)) throw new Error(failing.text);
        const q = Object.fromEntries(new URLSearchParams(path.split('?')[1]));
        const key = [q.table_size, q.budget_pairs, q.rotate_seats, q.pod].join('|');
        if (!(key in plans)) throw new Error('no stored plan for ' + key);
        return plans[key];
      }
      return {};
    },
    currentRevision: () => 'rev@one', commanderQuery: '', decks: () => [], currentDeckId: () => null,
    activePaired: () => null, setActivePaired: (job) => accepted.push(job.series_id), pairedHistory: () => history || [], readinessAudit: () => null,
    setReadinessAudit() {}, pollPaired: (id) => polled.push(id), entries: () => [], commander: ['x'], poolCardById: () => null, openCard() {},
  };
  const remount = () => {
    renderToken += 1;
    body.replaceChildren();
    paired.renderPairedComparisonSection(body, { ...deps });
  };
  remount();
  const byId = (id) => body.all().find((n) => n.id === id);
  return { paired, body, byId, calls, toasts, remount, startErrors, accepted, polled };
}
function opts(select) { return select.children.filter((c) => c.tagName === 'OPTION').map((o) => ({ value: o.value || o.attrs.value, text: o.textContent })); }
async function pick(page, id, value) { const el = page.byId(id); el.value = String(value); el.fire('change'); await flush(); }
"""


def _paired_node(script: str, plans: dict[str, object], *, lock_at_four: bool = False) -> object:
    from tests.unit.test_seats_5_6_part_a_1661 import _DOM

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")  # NOT_RUN, never PASS
    prelude = (
        f"const PLANS = {json.dumps(plans)}; const LOCK_AT_FOUR = {json.dumps(lock_at_four)};\n"
        + _PAIRED_HARNESS
    )
    done = subprocess.run(
        [node, "-e", _DOM + prelude + f"(async () => {{ {script} }})();"],
        capture_output=True,
        text=True,
        check=True,
        cwd=STATIC,
        timeout=60,
    )
    return json.loads(done.stdout)


def _plans(client: TestClient, combos: list[tuple[int, int, bool, str]]) -> dict[str, object]:
    plans: dict[str, object] = {}
    for seats, budget, rotate, pod in combos:
        url = (
            f"/api/simulations/paired-plan?budget_pairs={budget}&table_size={seats}"
            f"&rotate_seats={'true' if rotate else 'false'}&pod={pod}"
        )
        res = client.get(url, headers=HEADERS)
        assert res.status_code == 200, res.text
        plans[f"{seats}|{budget}|{'true' if rotate else 'false'}|{pod}"] = res.json()
    return plans


def test_series_dialog_with_the_lock_at_four_locks_five_and_six_and_says_why(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the server's lock, set back in memory
    client = lab["client"]
    assert isinstance(client, TestClient)
    plans = _plans(
        client, [(4, 40, True, "precon"), (6, 36, True, "precon"), (6, 40, True, "precon")]
    )
    out = _paired_node(
        """
const page = mount(LOCK_AT_FOUR, PLANS);
await flush();
const first = { sizes: opts(page.byId('paired-table-size-select')), note: page.byId('paired-table-note').textContent,
  rotate: page.byId('paired-rotate-text').textContent, disabled: page.byId('paired-start-btn').disabled,
  budget: page.byId('paired-budget-select').value, url: page.calls.map((c) => c.path)[0] };
await pick(page, 'paired-table-size-select', 6);
const six = { rotate: page.byId('paired-rotate-text').textContent, disabled: page.byId('paired-start-btn').disabled,
  budgets: opts(page.byId('paired-budget-select')), budget: page.byId('paired-budget-select').value,
  plan: page.byId('paired-plan').textContent, estimate: page.byId('paired-estimate').textContent };
page.byId('paired-base-select').value = 'rev@base';
page.byId('paired-variant-select').value = 'rev@one';
page.byId('paired-start-btn').parent.fire('submit');
await flush();
await pick(page, 'paired-budget-select', 40);
const sixIncomplete = page.byId('paired-plan').textContent;
console.log(JSON.stringify({ first, six, sixIncomplete, posts: page.calls.filter((c) => c.method === 'POST').length, toasts: page.toasts }));
""",
        plans,
        lock_at_four=True,
    )
    assert isinstance(out, dict)
    first, six = out["first"], out["six"]
    assert [o["text"] for o in first["sizes"]] == [
        "2 Sitze",
        "3 Sitze",
        "4 Sitze",
        "5 Sitze (nicht freigegeben)",
        "6 Sitze (nicht freigegeben)",
        "7 Sitze (nicht freigegeben)",
        "8 Sitze (nicht freigegeben)",
    ]
    assert "5 bis 8 Sitze sind nicht freigegeben" in first["note"]
    assert first["rotate"] == "Sitze 1\u20134 rotieren" and first["disabled"] is False
    assert first["budget"] == "40"
    assert first["url"] == (
        "/api/simulations/paired-plan?budget_pairs=40&table_size=4&rotate_seats=true&pod=precon"
    )
    # six seats: plannable, not startable
    assert six["rotate"] == "Sitze 1\u20136 rotieren" and six["disabled"] is True
    values = [o["value"] for o in six["budgets"]]
    assert {"36", "72", "144"} <= set(values) and six["budget"] == "36"
    assert "Tisch mit 6 Sitzen" in six["plan"]
    assert "36 Paare, also 36 Partien je Arm" in six["plan"]
    assert "Rotation vollständig: 1 Block" in six["plan"]
    assert "Aufwand: bis zu 72 Partien (36 je Arm)" in six["plan"]
    opponents = ", ".join(launch.pod_opponent_ids("precon", 5))
    assert f"Gegner (Sitz 2 bis 6): {opponents}" in six["plan"]
    assert "Tische mit 6 Sitzen sind nicht freigegeben" in six["plan"]  # the server's own text
    est = six["estimate"]  # #1661 part B: a rough orientation from table A, never a floor
    assert est.startswith("Dauer: grobe Orientierung ~") and "weder Untergrenze" in est
    assert "bis zu 72 Partien" in est and "mindestens" not in est
    # a locked table never posts
    assert out["posts"] == 0 and any("nicht freigegeben" in t for t in out["toasts"])
    assert "Rotation unvollständig: 1 volle Blöcke plus 4 Paare" in out["sixIncomplete"]


def test_series_dialog_under_the_shipped_lock_offers_all_sizes_and_posts_the_table_size(
    lab: dict[str, object],
) -> None:
    client = lab["client"]
    assert isinstance(client, TestClient)
    plans = _plans(client, [(4, 40, True, "precon"), (5, 25, True, "precon")])
    out = _paired_node(
        """
const page = mount(LOCK_AT_FOUR, PLANS);
await flush();
const sizes = opts(page.byId('paired-table-size-select')).map((o) => o.text);
const note = page.byId('paired-table-note');
page.byId('paired-base-select').value = 'rev@base';
page.byId('paired-variant-select').value = 'rev@one';
const form = page.byId('paired-start-btn').parent;
form.fire('submit'); await flush();
await pick(page, 'paired-table-size-select', 5);
const five = { disabled: page.byId('paired-start-btn').disabled, plan: page.byId('paired-plan').textContent };
form.fire('submit'); await flush();
console.log(JSON.stringify({ sizes, noteShown: note !== undefined, five, posts: page.calls.filter((c) => c.method === 'POST').map((c) => c.payload) }));
""",
        plans,
    )
    assert isinstance(out, dict)
    assert out["sizes"] == [f"{n} Sitze" for n in range(2, 9)]  # 2 to 8 since #1672
    assert out["noteShown"] is False  # nothing is locked, so no lock note
    assert out["five"]["disabled"] is False
    assert "nicht freigegeben" not in out["five"]["plan"]  # released: the server says no lock text
    four, five = out["posts"]
    assert "table_size" not in four and four["pod"] == "precon" and four["budget_pairs"] == 40
    assert five["table_size"] == 5 and five["budget_pairs"] == 25 and five["rotate_seats"] is True


def test_series_dialog_shows_the_servers_refusal_instead_of_a_plan(lab: dict[str, object]) -> None:
    client = lab["client"]
    assert isinstance(client, TestClient)
    plans = _plans(client, [(4, 40, True, "precon")])
    out = _paired_node(
        """
const page = mount(LOCK_AT_FOUR, PLANS, { match: 'table_size=5', text: 'Der Gegnertisch mixed nennt nur 3 Decks' });
await flush();
await pick(page, 'paired-table-size-select', 5);
console.log(JSON.stringify({ plan: page.byId('paired-plan').textContent }));
""",
        plans,
    )
    assert isinstance(out, dict)
    assert (
        out["plan"]
        == "Planung nicht verfügbar (unbekannt): Der Gegnertisch mixed nennt nur 3 Decks"
    )


def test_series_dialog_duration_is_measured_for_four_seats_only_and_monitor_names_the_table() -> (
    None
):
    out = _paired_node(
        """
const p = loadPaired(false);
console.log(JSON.stringify({
  four: p.estimatePairedText(40, 4), fourDefault: p.estimatePairedText(40, 4, 4),
  five: p.estimatePairedText(25, 4, 5), two: p.estimatePairedText(10, 4, 2),
  mon5: p.pairedMonitorTableText({ seed_plan: { player_count: 5 }, tested_seats: [0, 1, 2, 3, 4] }),
  monOld: p.pairedMonitorTableText({}),
  opts: p.pairedTableOptions().map((o) => [o.seats, o.locked]),
  optsAtFour: loadPaired(true).pairedTableOptions().map((o) => [o.seats, o.locked]),
  noteAtFour: loadPaired(true).pairedLockNote(), note: p.pairedLockNote(),
  b5: p.pairedBudgetOptions(5, true).map((o) => o.value), b4: p.pairedBudgetOptions(4, true).map((o) => o.value),
}));
""",
        {},
    )
    assert isinstance(out, dict)
    assert out["four"].startswith("Dauer: mindestens ~8,9 min für bis zu 80 Partien")
    assert out["fourDefault"] == out["four"]
    for key, games in (("two", "20"),):  # five seats: test_seats56_evaluation.py (#1661)
        assert out[key].startswith("Dauer: unbekannt (UNKNOWN)")
        assert f"bis zu {games} Partien" in out[key] and "mindestens" not in out[key]
    assert out["five"].startswith("Dauer: grobe Orientierung ~")
    assert "mindestens" not in out["five"]
    assert out["mon5"] == "Tisch: 5 Sitze, getestete Sitze: 5."
    assert out["monOld"] == "Tisch: Sitzzahl unbekannt (ältere Serie)."
    assert out["opts"] == [[n, False] for n in range(2, 9)]
    assert out["optsAtFour"] == [[n, n > 4] for n in range(2, 9)]
    assert out["note"] == ""  # nothing locked: no note, never "9 und 8 Sitze"
    assert out["noteAtFour"].startswith("5 bis 8 Sitze sind nicht freigegeben")
    assert out["b5"] == [20, 25, 40, 50, 60, 100, 200] and out["b4"] == [
        16,
        20,
        32,
        40,
        60,
        64,
        100,
        200,
    ]


def test_series_dialog_lock_line_follows_the_server_constant_and_the_script_stays_clean() -> None:
    import re

    js = (STATIC / "paired.js").read_text(encoding="utf-8")
    declared = re.search(r"const PAIRED_RELEASED_SEATS = (\d+);", js)
    assert declared is not None and int(declared.group(1)) == launch.MAX_RELEASED_SEATS
    assert re.search(r"const PAIRED_MIN_SEATS = (\d+);", js).group(1) == str(launch.MIN_SEATS)  # type: ignore[union-attr]
    assert re.search(r"const PAIRED_MAX_SEATS = (\d+);", js).group(1) == str(launch.MAX_SEATS)  # type: ignore[union-attr]
    for banned in (".innerHTML", ".outerHTML", "eval(", ".toFixed(", "style:", "style =", "style="):
        assert banned not in js, banned


@pytest.mark.parametrize("mixed", [False, True], ids=["precons", "precons-and-deck-state"])
def test_a_five_seat_series_started_with_the_switch_does_not_resume_under_the_lock(
    lab: dict[str, object], monkeypatch: pytest.MonkeyPatch, mixed: bool
) -> None:
    """Review #1708 (P2): a five-seat series started with the switch and then interrupted is not
    resumed while the lock is 4, also when one opponent is a Studio deck state (the precons alone
    are only three, the table is five): the whole table is checked, before the split."""
    client = lab["client"]
    revs = lab["revs"]
    folder = Path(str(lab["folder"]))
    assert isinstance(client, TestClient) and isinstance(revs, dict)
    opponents = list(launch.pod_opponent_ids("precon", 4))
    if mixed:
        res = client.post(
            "/api/decks/other-b2/revisions",
            headers=HEADERS,
            json={"cards": _cards(45), "note": "opp", "branch": "main"},
        )
        assert res.status_code == 200, res.text
        opponents = [*opponents[:3], res.json()["revision_id"]]
    store = StudioStore.open(folder)
    try:
        job = paired_series.paired_series_manager.start_series(
            store,
            folder,
            base_revision_id=revs["base"],
            variant_revision_id=revs["variant"],
            pod="precon",
            opponent_ids=opponents,
            budget_pairs=25,
            look_every_pairs=100,
            allow_unreleased_seats=True,
        )
    finally:
        store.close()
    assert job.tested_seats == [0, 1, 2, 3, 4]
    _finished(lab, job.series_id)
    path = folder / "games" / f"{job.series_id}.paired.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["status"] = "cancelled"
    path.write_text(json.dumps(raw), encoding="utf-8")
    monkeypatch.setattr(launch, "MAX_RELEASED_SEATS", 4)  # the lock, set back in memory
    with pytest.raises(ValueError, match="tables of 5 seats are locked"):
        paired_series.paired_series_manager.resume_series(
            folder,
            job.series_id,
            play_override=lambda *_a: {"exposure": None, "failure_class": None},
        )


def test_the_series_list_text_says_unbewacht_n_von_N_and_vergleichbar_and_unknown_is_text() -> None:
    """S1 Rest (#1660): the guard of a series in words; unknown is never 0, numbers via num()."""
    out = _paired_node(
        """
const p = loadPaired(false);
const g = (guard) => p.pairedGuardParts(guard);
console.log(JSON.stringify({
  ok: g({ violation: false, unguarded: 1, finished: 2, comparable_keys: 1 }),
  zero: g({ violation: false, unguarded: 0, finished: 48, comparable_keys: 0 }),
  nocmp: g({ violation: false, unguarded: 1, finished: 2 }),
  nocmp_null: g({ violation: false, unguarded: 1, finished: 2, comparable_keys: null }),
  none: g(null), undef: g(undefined), nofinished: g({ violation: false, unguarded: null, finished: null, comparable_keys: null }),
  violation: g({ violation: true, unguarded: null, finished: null, comparable_keys: null }),
  error: g({ error: "Journal ohne lesbares Manifest, nicht prüfbar" }),
}));
""",
        {},
    )
    assert isinstance(out, dict)
    assert out["ok"]["short"] == "unbewacht 1/2"
    assert "vergleichbar: 1 Schlüssel mit mindestens 2 Partien" in out["ok"]["text"]
    assert (
        out["zero"]["short"] == "unbewacht 0/48"
        and "vergleichbar: 0 Schlüssel" in out["zero"]["text"]
    )
    assert "vergleichbar: unbekannt viele Schlüssel" in out["nocmp"]["text"]
    assert "vergleichbar: unbekannt viele Schlüssel" in out["nocmp_null"]["text"]
    for key in ("none", "undef", "nofinished"):
        assert out[key]["short"] == "unbekannt" and "0/0" not in out[key]["text"]
    assert out["violation"]["short"] == "DETERMINISM_VIOLATION"
    assert out["error"]["short"] == "nicht prüfbar" and "nicht prüfbar" in out["error"]["text"]
    assert all("verglichen:" not in v["text"] for v in out.values())


def test_the_saved_series_table_shows_the_guard_of_each_series_in_its_own_cell() -> None:
    out = _paired_node(
        """
const history = [
  { series_id: 'paired-a', status: 'completed', determinism_guard: { violation: false, unguarded: 1, finished: 2, comparable_keys: 1 } },
  { series_id: 'paired-b', status: 'completed', determinism_guard: null },
];
mount(false, {}, null, history);
const slot = document.getElementById('paired-history-slot');
const cells = slot.all().filter((n) => n.tagName === 'TD' && n.className === 'paired-guard');
const heads = slot.all().filter((n) => n.tagName === 'TH').map((n) => n.textContent);
console.log(JSON.stringify({ cells: cells.map((c) => c.textContent), heads, title: cells[0].attrs.title }));
""",
        {},
    )
    assert isinstance(out, dict)
    assert out["cells"] == ["unbewacht 1/2", "unbekannt"] and "Wächter" in out["heads"]
    assert "vergleichbar: 1 Schlüssel mit mindestens 2 Partien" in out["title"]


def test_pending_series_start_survives_table_change_and_allows_retry() -> None:
    out = _paired_node(
        """
let rejectStart;
const page = mount(false, PLANS, null, null, () => new Promise((resolve, reject) => {
  rejectStart = reject;
}));
await flush();
page.byId('paired-base-select').value = 'rev@base';
page.byId('paired-variant-select').value = 'rev@variant';
await pick(page, 'paired-table-size-select', 8);
const button = page.byId('paired-start-btn');
button.parent.fire('submit');
await pick(page, 'paired-table-size-select', 6);
const locked = button.disabled;
button.parent.fire('submit');
const postedSeats = () => page.calls.filter(c => c.method === 'POST').map(c => c.payload.table_size);
const pending = postedSeats();
rejectStart(new Error('start failed'));
await flush();
const retryEnabled = !button.disabled;
button.parent.fire('submit');
console.log(JSON.stringify({ locked, pending, retryEnabled, retried: postedSeats() }));
""",
        {},
    )
    assert out == {"locked": True, "pending": [8], "retryEnabled": True, "retried": [8, 6]}


@pytest.mark.parametrize("first_outcome", ["resolve", "reject"])
def test_pending_series_start_survives_remount_and_reenables_the_new_form(
    first_outcome: str,
) -> None:
    """The tab can remount while the start POST is unresolved (e.g. background batch polling)."""
    out = _paired_node(
        f"const firstOutcome = {json.dumps(first_outcome)};"
        + """
const requests = [];
const page = mount(false, PLANS, null, null, () => new Promise((resolve, reject) => {
  requests.push({ resolve, reject });
}));
const setup = async (seats) => {
  await pick(page, 'paired-table-size-select', seats);
  page.byId('paired-base-select').value = 'rev@base';
  page.byId('paired-variant-select').value = 'rev@variant';
  return page.byId('paired-start-btn');
};
const posted = () => page.calls.filter(c => c.method === 'POST').map(c => c.payload.table_size);
await flush();
const before = await setup(8);
before.parent.fire('submit');
page.remount();
const lockedOnMount = page.byId('paired-start-btn').disabled;
const current = await setup(6);
const lockedAfterEdit = current.disabled;
current.parent.fire('submit');  // guard a forced submit as well as a disabled button
const pending = posted();
if (firstOutcome === 'resolve') requests[0].resolve({ series_id: 'first' });
else requests[0].reject(new Error('start failed'));
await flush();
const enabledAfterSettlement = !current.disabled;
current.parent.fire('submit');
const retried = posted();
const lockedAgain = current.disabled;
requests.at(-1).resolve({ series_id: 'second' });
await flush();
console.log(JSON.stringify({ remounted: before !== current, lockedOnMount, lockedAfterEdit, pending,
  enabledAfterSettlement, retried, lockedAgain, enabledAgain: !current.disabled,
  accepted: page.accepted, polled: page.polled, errors: page.startErrors }));
""",
        {},
    )
    accepted = ["first", "second"] if first_outcome == "resolve" else ["second"]
    assert out == {
        "remounted": True,
        "lockedOnMount": True,
        "lockedAfterEdit": True,
        "pending": [8],
        "enabledAfterSettlement": True,
        "retried": [8, 6],
        "lockedAgain": True,
        "enabledAgain": True,
        "accepted": accepted,
        "polled": accepted,
        "errors": [] if first_outcome == "resolve" else ["start failed"],
    }


@pytest.mark.parametrize(
    ("seats", "mode"), [(6, "explore"), (8, "estimate"), (6, "decide"), (8, None)]
)
def test_dialog_method_survives_series_resume_and_indexed_export(
    lab: dict[str, object], seats: int, mode: str | None
) -> None:
    client, folder, player_factory = lab["client"], lab["folder"], lab["player"]
    assert isinstance(client, TestClient) and isinstance(folder, Path) and callable(player_factory)
    args = {"run_mode": mode} if mode else {}
    response = client.post(
        "/api/simulations/paired",
        headers=HEADERS,
        json=_body(
            lab, table_size=seats, budget_pairs=24, look_every_pairs=8, rotate_seats=False, **args
        ),
    )
    assert response.status_code == 200, response.text
    sid = response.json()["series_id"]
    raw = _finished(lab, sid)
    assert raw["seed_plan"].get("run_mode") == mode
    if mode == "estimate":
        assert raw["look_every_pairs"] == 24
        assert raw["pairs_attempted"] == 24
    if mode == "explore":
        assert raw["pairs_attempted"] < 24
    assert raw["result"]["stop_reason"] == "DECIDED_ABOVE"
    raw["status"] = "interrupted"
    if mode is None:
        raw["seed_plan"].pop("purpose", None)
    (folder / "games" / f"{sid}.paired.json").write_text(json.dumps(raw), encoding="utf-8")
    fresh = paired_series.PairedSeriesManager()
    assert fresh.list_series(folder)[0]["seed_plan"].get("run_mode") == mode
    player = player_factory(seats, raw["base_deck_id"], raw["variant_deck_id"])
    resumed = fresh.resume_series(folder, sid, play_override=player)
    assert resumed.seed_plan.get("run_mode") == mode
    completed = _finished(lab, sid)
    assert completed["seed_plan"].get("run_mode") == mode
    assert client.post("/api/experiments/rebuild-index", headers=HEADERS).status_code == 200
    series_path = folder / "games" / f"{sid}.paired.json"
    stored = series_path.read_bytes()
    response = client.get(f"/api/experiments/{sid}/export?format=json", headers=HEADERS)
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["question"]["run_mode"] == report["run_manifest"]["run_mode"] == mode
    decl = report["question"]["method_declaration"]
    if mode:
        assert decl["mode"] == mode
        assert decl["purpose"] == ("exploration" if mode == "explore" else "confirmation")
        assert decl["stop_rule"] == ("fixed_n" if mode == "estimate" else "obf_looks")
    else:
        assert decl is None
    assert f"Modus: {mode or 'Unknown'}" in report["conditions_line"]
    html = client.get(f"/api/experiments/{sid}/export?format=html", headers=HEADERS)
    assert html.status_code == 200, html.text
    assert series_path.read_bytes() == stored
    if mode != "decide":
        expected = {
            "estimate": "Pair budget reached",
            "explore": "Planned stopping rule reached",
            None: "Recorded stopping rule reached (method unknown)",
        }[mode]
        assert report["results"]["decision_ci_pp"] is None
        assert report["results"]["decision_level_pct"] is None
        assert report["results"]["stop_reason"] == expected
        assert expected in html.text
        assert "Entscheidungs-CI (pp)" not in html.text
        assert "Entscheidungs-Niveau (%)" not in html.text
        assert report["results"]["difference_ci95_pp"] == completed["result"]["difference_ci95_pp"]
        assert "DECIDED_ABOVE" not in html.text
    else:
        assert report["results"]["decision_level_pct"] is not None
        assert "DECIDED_ABOVE" in html.text


def test_paired_form_passes_selected_method_to_start() -> None:
    out = _paired_node(
        """
const page = mount(false, PLANS);
await flush();
page.byId('paired-base-select').value = 'rev@base';
page.byId('paired-variant-select').value = 'rev@variant';
await pick(page, 'paired-table-size-select', 8);
for (const id of ['paired-look-select', 'paired-budget-select']) {
  const select = page.byId(id);
  Object.defineProperty(select, 'options', { get: () => select.children });
}
for (const mode of ['decide', 'explore', 'estimate']) {
  await pick(page, 'paired-mode-select', mode);
  page.byId('paired-start-btn').parent.fire('submit');
  await flush();
}
console.log(JSON.stringify(page.calls.filter(c => c.method === 'POST').map(c => c.payload.run_mode)));
""",
        {},
    )
    assert out == ["decide", "explore", "estimate"]


def test_paired_history_shows_the_method_used_to_generate_the_result() -> None:
    out = _paired_node(
        """
const history = ['decide', 'estimate', 'explore', undefined].map((mode, index) => ({
  series_id: 'p' + index, status: 'completed', seed_plan: {run_mode: mode},
  result: { status: 'DECIDED', answer: 'ABOVE', difference_pp: 20 },
}));
mount(false, {}, null, history);
const slot = document.getElementById('paired-history-slot');
console.log(JSON.stringify(slot.all().filter(n => n.tagName === 'TR').slice(1).map(n => n.textContent)));
""",
        {},
    )
    assert isinstance(out, list)
    decide, estimate, explore, legacy = out
    assert "Decide" in decide and "Entschieden" in decide
    assert "Estimate" in estimate and "Fixed-budget estimate" in estimate
    assert "Explore" in explore and "Exploratory result" in explore
    assert "Entschieden" not in estimate and "Entschieden" not in explore
    assert "Unknown" in legacy and "Entschieden" not in legacy


def test_paired_monitor_preserves_descriptive_methods_when_the_internal_stop_is_decisive() -> None:
    out = _paired_node(
        """
const paired = loadPaired(false);
const result = {
  status: 'DECIDED', stop_reason: 'DECIDED_ABOVE', answer: 'ABOVE',
  decision_ci_pp: [15, 30], decision_level_pct: 95, difference_pp: 20,
  difference_ci95_pp: [7, 42], sign_test_p_value: 0.001,
};
const contents = Object.fromEntries(['decide', 'estimate', 'explore', 'unknown'].map(mode => [
  mode, paired.renderPairedMonitor(h, {
    series_id: 'p-' + mode, status: 'completed', pod: 'precon',
    seed_plan: mode === 'unknown' ? {purpose: 'confirmation'} : {run_mode: mode}, budget_pairs: 24,
    pairs_attempted: mode === 'estimate' ? 24 : 16, result,
  }, {}).textContent,
]));
contents.unknownLive = paired.renderPairedMonitor(h, {
  series_id: 'p-unknown-live', status: 'running', pod: 'precon',
  seed_plan: {purpose: 'confirmation'}, budget_pairs: 24, pairs_attempted: 16,
  interim: {...result, look_index: 2, looks_planned: 3, pairs_completed: 16, pairs_budget: 24},
}, {}).textContent;
console.log(JSON.stringify(contents));
""",
        {},
    )
    assert isinstance(out, dict)
    assert "Method: Unknown" in out["unknownLive"]
    assert "95% CI" in out["unknownLive"]
    assert "descriptive interim result only" in out["unknownLive"]
    assert "geplantem \u03b1-Verbrauch" not in out["unknownLive"]
    assert "DECIDED_ABOVE" not in out["decide"] and "Look-CI" in out["decide"]
    assert "Entschieden" in out["decide"]
    assert "Paar-Vorzeichentest (nur beschreibend)" in out["decide"]
    assert "p = 0,001" in out["decide"]
    assert "Seed-Vorzeichentest" not in out["decide"]
    assert "Pair budget reached" in out["estimate"]
    assert "Planned stopping rule reached" in out["explore"]
    assert "Recorded stopping rule reached (method unknown)" in out["unknown"]
    assert "Entschieden" not in out["unknown"]
    for mode in ("estimate", "explore", "unknown"):
        assert "95 %-CI" in out[mode]
        assert "DECIDED_ABOVE" not in out[mode]
        assert "Look-CI" not in out[mode] and "Sign-Test p" not in out[mode]
        assert "Vorzeichentest" not in out[mode] and "p = 0,001" not in out[mode]
