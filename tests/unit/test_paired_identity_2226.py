"""Plan-bound identity validation for paired series (#2226), synthetic data only."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.studio import paired_comparison, paired_series

BASE = "deck/base"
VARIANT = "deck/variant"
OPP1 = "deck/opp1"
OPP2 = "deck/opp2"
OPPONENTS = [OPP1, OPP2]


def _exposure(
    arm: str,
    seed: int,
    seat: int = 0,
    *,
    winners: list[int] | None = None,
    decks: list[str] | None = None,
    exposure_seed: int | None = None,
) -> dict[str, object]:
    deck_id = BASE if arm == "base" else VARIANT
    order = [deck_id, OPP1, OPP2]
    table = decks if decks is not None else [order[(i - seat) % 3] for i in range(3)]
    won = winners if winners is not None else [1]
    return {
        "game_id": f"g-{arm}-{seed}-{seat}",
        "seed": seed if exposure_seed is None else exposure_seed,
        "engine_commit": "a" * 40,
        "bridge_jar_sha256": "b" * 64,
        "pilot": "Pilot 1.0.0",
        "decision_policy": "policy-1",
        "winner_seats": won,
        "seats": [
            {
                "seat": s,
                "deck_id": table[s],
                "win_credit": 1.0 / len(won) if s in won else 0.0,
            }
            for s in range(3)
        ],
    }


def _played(arm: str, seed: int, seat: int = 0, **kw: object) -> dict[str, object]:
    return {"exposure": _exposure(arm, seed, seat, **kw), "failure_class": None}  # type: ignore[arg-type]


def _run(player: object, **kw: object) -> dict[str, object]:
    return paired_comparison.run_comparison_series(  # type: ignore[return-value]
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=[1, 2],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        opponent_ids=OPPONENTS,
        play=player,  # type: ignore[arg-type]
        **kw,  # type: ignore[arg-type]
    )


def _job(tmp_path: Path) -> paired_series.PairedSeriesJob:
    job = paired_series.PairedSeriesJob(
        series_id="paired-identity-2226",
        data_folder=tmp_path,
        base_ref=BASE,
        variant_ref=VARIANT,
        base_deck=SimpleNamespace(deck_id=BASE),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(deck_id=VARIANT),  # type: ignore[arg-type]
        opponents=[SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)],  # type: ignore[list-item]
        paths_by_deck_id={},
        pod_name="test",
        seeds=[1, 2],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        threshold_pp=0.0,
    )
    job.status = "running"
    return job


def _misseated_player(arm: str, seed: int, seat: int) -> dict[str, object]:
    if seed == 2 and arm == "variant":
        # The variant deck is not at the tested seat, yet the seat won: no credit.
        return _played(arm, seed, seat, winners=[0], decks=[OPP1, VARIANT, OPP2])
    return _played(arm, seed, seat, winners=[1])


def test_i01_live_and_final_agree_one_valid_one_censored_zero_pp(tmp_path: Path) -> None:
    final = _run(_misseated_player)
    assert final["pairs_completed"] == 1
    assert final["pairs_censored"] == 1
    assert final["difference_pp"] == 0.0
    assert final["failure_classes"]["variant"] == {"Misseated": 1}  # type: ignore[index]

    job = _job(tmp_path)
    for seed in (1, 2):
        for arm in ("base", "variant"):
            job._live_games[(arm, seed, 0)] = _misseated_player(arm, seed, 0)  # type: ignore[assignment]
    # An out-of-plan key must not enter the live view or its budget.
    job._live_games[("base", 999, 0)] = _played("base", 999, winners=[0])  # type: ignore[assignment]
    job._live_games[("variant", 999, 0)] = _played("variant", 999, winners=[0])  # type: ignore[assignment]
    view = job.to_dict()
    interim = view["interim_comparison"]
    assert interim["pairs_completed"] == 1  # type: ignore[index]
    assert interim["pairs_censored"] == 1  # type: ignore[index]
    assert interim["difference_pp"] == 0.0  # type: ignore[index]
    rows = view["seed_pairs"]
    assert [row["seed"] for row in rows] == [1, 2]  # type: ignore[union-attr]
    assert rows[1]["status"] == "censored"  # type: ignore[index]


def test_i02_exposure_seed_mismatch_censors() -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        if seed == 2 and arm == "variant":
            return _played(arm, seed, seat, winners=[0], exposure_seed=99)
        return _played(arm, seed, seat, winners=[1])

    final = _run(player)
    assert final["pairs_completed"] == 1 and final["pairs_censored"] == 1
    assert final["failure_classes"]["variant"] == {"SeedMismatch": 1}  # type: ignore[index]


def test_i03_swapped_opponents_censor() -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        if seed == 2 and arm == "variant":
            return _played(arm, seed, seat, winners=[0], decks=[VARIANT, OPP2, OPP1])
        return _played(arm, seed, seat, winners=[1])

    final = _run(player)
    assert final["pairs_completed"] == 1 and final["pairs_censored"] == 1
    assert final["failure_classes"]["variant"] == {"OpponentMismatch": 1}  # type: ignore[index]


def test_exposure_and_failure_together_censor() -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        played = _played(arm, seed, seat, winners=[0])
        if seed == 2 and arm == "variant":
            played["failure_class"] = "EngineError"
        return played

    final = _run(player)
    assert final["pairs_completed"] == 1 and final["pairs_censored"] == 1
    assert final["failure_classes"]["variant"] == {"ExposureAndFailure": 1}  # type: ignore[index]


def _progress_line(arm: str, seed: int, seat: int, played: dict[str, object]) -> str:
    return json.dumps({"arm": arm, "seed": seed, "seat": seat, "played": played})


def _load(path: Path) -> dict[tuple[str, int, int], object]:
    return paired_series.PairedSeriesManager._load_progress_jsonl(  # type: ignore[return-value]
        path,
        plan_units={(1, 0), (2, 0)},
        deck_ids={"base": BASE, "variant": VARIANT},
        opponent_ids=OPPONENTS,
    )


def test_i06_duplicate_progress_key_identical_dedupes_conflicting_raises(
    tmp_path: Path,
) -> None:
    played = _played("base", 1, winners=[0])
    path = tmp_path / "progress.jsonl"
    line = _progress_line("base", 1, 0, played)
    path.write_text(line + "\n" + line + "\n", encoding="utf-8")
    assert list(_load(path)) == [("base", 1, 0)]

    conflicting = _played("base", 1, winners=[1])
    path.write_text(
        line + "\n" + _progress_line("base", 1, 0, conflicting) + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="nicht fortsetzbar"):
        _load(path)


def test_i07_malformed_complete_line_raises_torn_last_line_discarded(
    tmp_path: Path,
) -> None:
    path = tmp_path / "progress.jsonl"
    good = _progress_line("base", 1, 0, _played("base", 1, winners=[0]))
    path.write_text(good + "\n{not json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="nicht fortsetzbar"):
        _load(path)
    # Torn final line (no trailing newline): discarded, the complete line loads.
    path.write_text(good + '\n{"arm": "var', encoding="utf-8")
    assert list(_load(path)) == [("base", 1, 0)]


def test_progress_rejects_bad_arm_out_of_plan_and_identity_mismatch(
    tmp_path: Path,
) -> None:
    path = tmp_path / "progress.jsonl"
    for record in (
        _progress_line("other", 1, 0, _played("base", 1)),
        _progress_line("base", 999, 0, _played("base", 999)),
        _progress_line("base", 1, 0, _played("base", 1, exposure_seed=7)),
    ):
        path.write_text(record + "\n", encoding="utf-8")
        with pytest.raises(ValueError, match="nicht fortsetzbar"):
            _load(path)


def test_append_is_idempotent_and_keeps_first_on_conflict(tmp_path: Path) -> None:
    # S2: an exact retry is a no-op; a conflicting repeat is rejected
    # explicitly, the first record stays and takes the only credit.
    job = _job(tmp_path)
    played = _played("base", 1, winners=[0])
    job._append_game_result("base", 1, 0, copy.deepcopy(played))  # type: ignore[arg-type]
    job._append_game_result("base", 1, 0, copy.deepcopy(played))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Widersprüchlicher"):
        job._append_game_result("base", 1, 0, _played("base", 1, winners=[1]))  # type: ignore[arg-type]
    lines = job.progress_file().read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert job._live_games[("base", 1, 0)] == played


def test_tested_seats_duplicate_or_out_of_range_rejected() -> None:
    player = lambda arm, seed, seat: _played(arm, seed, seat)  # noqa: E731
    with pytest.raises(ValueError, match="tested_seats"):
        paired_comparison.run_comparison_series(
            base_deck_id=BASE,
            variant_deck_id=VARIANT,
            seeds=[1, 2],
            tested_seats=[0, 0],
            budget_pairs=2,
            look_every_pairs=2,
            opponent_ids=OPPONENTS,
            play=player,  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="tested_seats"):
        paired_comparison.run_comparison_series(
            base_deck_id=BASE,
            variant_deck_id=VARIANT,
            seeds=[1, 2],
            tested_seats=[3],
            budget_pairs=2,
            look_every_pairs=2,
            opponent_ids=OPPONENTS,
            play=player,  # type: ignore[arg-type]
        )
    raw: dict[str, object] = {
        "opponent_deck_ids": OPPONENTS,
        "seed_plan": {"first_seed": 1, "seeds_planned": 2},
        "tested_seats": [0, 0],
        "budget_pairs": 2,
        "threshold_pp": 0.0,
    }
    assert paired_series.PairedSeriesManager._is_disk_resumable(raw) is False
    raw["tested_seats"] = [3]
    assert paired_series.PairedSeriesManager._is_disk_resumable(raw) is False


@pytest.mark.parametrize("field", ["base_deck_id", "variant_deck_id"])
@pytest.mark.parametrize("bad", [123, None, ""])
def test_disk_resumable_requires_string_arm_deck_ids(
    tmp_path: Path, field: str, bad: object
) -> None:
    # Otherwise resumable on disk; a non-string arm deck id must not be
    # filtered out (that skipped the arm's progress identity check while
    # resume_series validates strictly and raises).
    deck_dir = tmp_path / "games" / "paired_decks" / "paired-identity-2226"
    deck_dir.mkdir(parents=True)
    (deck_dir / "base-a.json").write_text("{}", encoding="utf-8")
    (deck_dir / "variant-b.json").write_text("{}", encoding="utf-8")
    raw: dict[str, object] = {
        "series_id": "paired-identity-2226",
        "base_deck_id": BASE,
        "variant_deck_id": VARIANT,
        "opponent_deck_ids": OPPONENTS,
        "seed_plan": {"first_seed": 1, "seeds_planned": 2},
        "tested_seats": [0],
        "budget_pairs": 2,
        "threshold_pp": 0.0,
    }
    manager = paired_series.PairedSeriesManager
    assert manager._is_disk_resumable(raw, tmp_path) is True
    assert manager._is_disk_resumable({**raw, field: bad}, tmp_path) is False
    # An absent id is a legacy series (resume binds the snapshot deck id).
    missing = {key: value for key, value in raw.items() if key != field}
    assert manager._is_disk_resumable(missing, tmp_path) is True


def test_i10_fixed_seat_is_not_a_rotation() -> None:
    fixed = paired_series.rotation_plan(4, 4, rotate_seats=False)
    assert fixed["tested_seats"] == [0]
    assert fixed["pairs_per_block"] == 4
    assert fixed["seat_mode"] == "fixed_test_seat"
    assert fixed["block_complete"] is True
    assert fixed["rotation_complete"] is False
    rotated = paired_series.rotation_plan(4, 16, rotate_seats=True)
    assert rotated["pairs_per_block"] == 16
    assert rotated["seat_mode"] == "seat_rotation"
    assert rotated["block_complete"] is True
    assert rotated["rotation_complete"] is True
    short_fixed = paired_series.rotation_plan(4, 6, rotate_seats=False)
    assert short_fixed["block_complete"] is False
    assert short_fixed["rotation_complete"] is False

    final = _run(lambda arm, seed, seat: _played(arm, seed, seat, winners=[1]))
    labels = [row["label"] for row in final["consistency_table"]["rows"]]  # type: ignore[index,union-attr]
    assert any("fester Testsitz" in label for label in labels)
    assert not any("sitzrotiert" in label for label in labels)

    js = (Path(paired_series.__file__).parent / "static" / "paired.js").read_text(encoding="utf-8")
    assert "fester Testsitz" in js


def test_draw_is_a_valid_terminal_result_in_series_and_progress(tmp_path: Path) -> None:
    # winner_seats=[] with credit 0.0 everywhere is a draw, not a censoring
    # (card_outcomes._credit: no winners -> ("draw", 0.0)).
    credit, problem = paired_comparison.validate_played_game(
        _played("base", 1, winners=[]), seed=1, seat=0, deck_id=BASE, opponent_ids=OPPONENTS
    )
    assert (credit, problem) == (0.0, None)

    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        return _played(arm, seed, seat, winners=[] if seed == 1 else [1])

    final = _run(player)
    assert final["pairs_completed"] == 2 and final["pairs_censored"] == 0
    assert final["pairs"][0]["base_credit"] == 0.0  # type: ignore[index]
    assert final["pairs"][0]["variant_credit"] == 0.0  # type: ignore[index]

    path = tmp_path / "progress.jsonl"
    path.write_text(
        _progress_line("base", 1, 0, _played("base", 1, winners=[])) + "\n", encoding="utf-8"
    )
    assert list(_load(path)) == [("base", 1, 0)]


@pytest.mark.parametrize("kind", ["foreign", "missing", "extra"])
def test_opponent_identity_must_match_planned_rotation(kind: str) -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        played = _played(arm, seed, seat, winners=[1])
        if seed == 2 and arm == "variant":
            exposure = played["exposure"]  # type: ignore[assignment]
            seats = exposure["seats"]  # type: ignore[index]
            if kind == "foreign":
                seats[2]["deck_id"] = "deck/foreign"  # type: ignore[index]
            elif kind == "missing":
                del seats[2]  # type: ignore[index]
            else:
                seats.append({"seat": 3, "deck_id": OPP1, "win_credit": 0.0})  # type: ignore[union-attr]
        return played

    final = _run(player)
    assert final["pairs_completed"] == 1 and final["pairs_censored"] == 1
    assert final["failure_classes"]["variant"] == {"OpponentMismatch": 1}  # type: ignore[index]


def test_legacy_path_only_when_opponent_ids_unknown() -> None:
    played = _played("variant", 1, winners=[1], decks=[VARIANT, OPP1, "deck/foreign"])
    credit, problem = paired_comparison.validate_played_game(
        played, seed=1, seat=0, deck_id=VARIANT, opponent_ids=OPPONENTS
    )
    assert (credit, problem) == (None, "OpponentMismatch")
    # Documented narrow legacy path: pod never recorded, opponents bound cross-arm only.
    credit, problem = paired_comparison.validate_played_game(
        played, seed=1, seat=0, deck_id=VARIANT
    )
    assert (credit, problem) == (0.0, None)


def test_winner_out_of_range_and_missing_winner_arbitrary_credit_censor() -> None:
    played = _played("base", 1, winners=[7])
    credit, problem = paired_comparison.validate_played_game(
        played, seed=1, seat=0, deck_id=BASE, opponent_ids=OPPONENTS
    )
    assert (credit, problem) == (None, "CreditMismatch")

    arbitrary = _played("base", 1, winners=[0])
    exposure = arbitrary["exposure"]  # type: ignore[assignment]
    del exposure["winner_seats"]  # type: ignore[index]
    exposure["seats"][0]["win_credit"] = 0.37  # type: ignore[index]
    credit, problem = paired_comparison.validate_played_game(
        arbitrary, seed=1, seat=0, deck_id=BASE, opponent_ids=OPPONENTS
    )
    assert (credit, problem) == (None, "CreditMismatch")

    # Missing winner list with a terminal credit pattern still validates.
    shared = _played("base", 1, winners=[0, 1])
    del shared["exposure"]["winner_seats"]  # type: ignore[index]
    credit, problem = paired_comparison.validate_played_game(
        shared, seed=1, seat=0, deck_id=BASE, opponent_ids=OPPONENTS
    )
    assert (credit, problem) == (0.5, None)


def test_expected_revision_and_deck_hash_are_checked_when_recorded() -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        played = _played(arm, seed, seat, winners=[1])
        tested = played["exposure"]["seats"][seat]  # type: ignore[index]
        tested["revision_id"] = f"{arm}@1"  # type: ignore[index]
        tested["deck_hash"] = ("a" if arm == "base" else "b") * 64  # type: ignore[index]
        if seed == 2 and arm == "variant":
            tested["revision_id"] = "variant@other"  # type: ignore[index]
        return played

    final = _run(
        player,
        expected_revision_ids={"base": "base@1", "variant": "variant@1"},
        expected_deck_hashes={"base": "a" * 64, "variant": "b" * 64},
    )
    assert final["pairs_completed"] == 1 and final["pairs_censored"] == 1
    assert final["failure_classes"]["variant"] == {"RevisionMismatch": 1}  # type: ignore[index]

    hash_played = _played("base", 1, winners=[1])
    hash_played["exposure"]["seats"][0]["deck_hash"] = "c" * 64  # type: ignore[index]
    credit, problem = paired_comparison.validate_played_game(
        hash_played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        expected_deck_hash="a" * 64,
    )
    assert (credit, problem) == (None, "DeckHashMismatch")


def test_torn_line_resume_cycle_twice(tmp_path: Path) -> None:
    job = _job(tmp_path)
    job._append_game_result("base", 1, 0, _played("base", 1, winners=[0]))  # type: ignore[arg-type]
    path = job.progress_file()
    with path.open("ab") as handle:  # crash mid-write of the next record
        handle.write(b'{"arm": "var')
    # First resume: the fragment is discarded by the loader and truncated by
    # the repair, so the replayed game overwrites it cleanly.
    assert list(_load(path)) == [("base", 1, 0)]
    job._ensure_progress_newline()
    job._append_game_result("variant", 1, 0, _played("variant", 1, winners=[0]))  # type: ignore[arg-type]
    assert sorted(_load(path)) == [("base", 1, 0), ("variant", 1, 0)]
    # Second resume after another torn tail: still loadable, still appendable.
    with path.open("ab") as handle:
        handle.write(b'{"arm": "base", "seed": 2, "se')
    assert sorted(_load(path)) == [("base", 1, 0), ("variant", 1, 0)]
    job._ensure_progress_newline()
    job._append_game_result("base", 2, 0, _played("base", 2, winners=[1]))  # type: ignore[arg-type]
    assert sorted(_load(path)) == [("base", 1, 0), ("base", 2, 0), ("variant", 1, 0)]
    for line in path.read_text(encoding="utf-8").splitlines():
        json.loads(line)


def test_complete_json_without_newline_is_not_duplicated(tmp_path: Path) -> None:
    job = _job(tmp_path)
    path = job.progress_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Finished record whose newline never landed: it loads as complete.
    path.write_text(_progress_line("base", 1, 0, _played("base", 1, winners=[0])), encoding="utf-8")
    loaded = _load(path)
    assert list(loaded) == [("base", 1, 0)]
    job._live_games.update(loaded)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Widersprüchlicher"):
        job._append_game_result("base", 1, 0, _played("base", 1, winners=[1]))  # type: ignore[arg-type]
    job._append_game_result("variant", 1, 0, _played("variant", 1, winners=[0]))  # type: ignore[arg-type]
    assert sorted(_load(path)) == [("base", 1, 0), ("variant", 1, 0)]
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


def test_append_rejects_out_of_plan_and_write_failure_retries(tmp_path: Path) -> None:
    job = _job(tmp_path)
    with pytest.raises(ValueError, match="außerhalb des Plans"):
        job._append_game_result("base", 999, 0, _played("base", 999, winners=[0]))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="außerhalb des Plans"):
        job._append_game_result("other", 1, 0, _played("base", 1, winners=[0]))  # type: ignore[arg-type]
    assert job._live_games == {}

    blocker = tmp_path / "games"
    blocker.write_text("not a folder", encoding="utf-8")
    with pytest.raises(OSError):
        job._append_game_result("base", 1, 0, _played("base", 1, winners=[0]))  # type: ignore[arg-type]
    # The failed write left no in-memory record: the retry records it once.
    assert job._live_games == {}
    blocker.unlink()
    job._append_game_result("base", 1, 0, _played("base", 1, winners=[0]))  # type: ignore[arg-type]
    assert list(job._live_games) == [("base", 1, 0)]
    assert len(job.progress_file().read_text(encoding="utf-8").splitlines()) == 1


# -- Nachaudit Block 7: budget-bound plan identity (S1), conflicting repeat
#    (S2) and qualified identity acceptance (S3). Synthetic data only. ------


def _played_n(arm: str, seed: int, seat: int, table: int, *, winner: int | None = None) -> dict:
    deck_id = BASE if arm == "base" else VARIANT
    opponents = [f"deck/opp{i}" for i in range(1, table)]
    order = [deck_id, *opponents]
    table_decks = [order[(i - seat) % table] for i in range(table)]
    won = [winner if winner is not None else (seat + 1) % table]
    return {
        "exposure": {
            "game_id": f"g-{arm}-{seed}-{seat}",
            "seed": seed,
            "engine_commit": "a" * 40,
            "bridge_jar_sha256": "b" * 64,
            "bridge_qualification_state": "ALIGNED_WITH_SEALED_EPOCH",
            "pilot": "Pilot 1.0.0",
            "decision_policy": "policy-1",
            "winner_seats": won,
            "seats": [
                {
                    "seat": s,
                    "deck_id": table_decks[s],
                    "win_credit": 1.0 if s in won else 0.0,
                }
                for s in range(table)
            ],
        },
        "failure_class": None,
    }


def _job_n(tmp_path: Path, table: int, budget: int, **kw: object) -> paired_series.PairedSeriesJob:
    seeds_planned = -(-budget // table)
    return paired_series.PairedSeriesJob(
        series_id="paired-budget-2226",
        data_folder=tmp_path,
        base_ref=BASE,
        variant_ref=VARIANT,
        base_deck=SimpleNamespace(deck_id=BASE),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(deck_id=VARIANT),  # type: ignore[arg-type]
        opponents=[SimpleNamespace(deck_id=f"deck/opp{i}") for i in range(1, table)],  # type: ignore[list-item]
        paths_by_deck_id={},
        pod_name="test",
        seeds=[100 + i for i in range(seeds_planned)],
        tested_seats=list(range(table)),
        budget_pairs=budget,
        look_every_pairs=budget,
        threshold_pp=0.0,
        **kw,  # type: ignore[arg-type]
    )


def test_s1_builder_65_of_72_witness_and_partial_rotation_6_7_8() -> None:
    units = paired_comparison.ordered_plan_units(list(range(100, 109)), list(range(8)), 65)
    assert len(units) == 65
    assert units[-1] == (108, 0)
    assert (108, 1) not in units  # seed index 8, seat index 1: outside budget
    for seats in (6, 7, 8):
        budget = seats * seats - 1  # partial rotation block
        plan = paired_series.rotation_plan(seats, budget, first_seed=100)
        assert plan["rotation_complete"] is False
        assert len(plan["plan_units"]) == budget  # type: ignore[arg-type]
        assert plan["plan_units"] == [  # type: ignore[comparison-overlap]
            [seed, seat]
            for seed, seat in paired_comparison.ordered_plan_units(
                list(range(100, 100 + seats)), list(range(seats)), budget
            )
        ]
    with pytest.raises(ValueError, match="exceeds"):
        paired_comparison.ordered_plan_units([1], [0, 1], 3)


def test_s1_extra_progress_rejected_everywhere_65(tmp_path: Path) -> None:
    job = _job_n(tmp_path, 8, 65)
    assert len(job.plan_units) == 65 and (108, 1) not in job.plan_units
    with pytest.raises(ValueError, match="außerhalb des Plans"):
        job._append_game_result("base", 108, 1, _played_n("base", 108, 1, 8))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="außerhalb des Plans"):
        job.mark_game_played("base", 108, 1)
    assert job.to_dict()["games_played"] == 0
    # Preload: the witness unit is rejected, not silently dropped.
    with pytest.raises(ValueError, match="außerhalb des Plans"):
        _job_n(
            tmp_path,
            8,
            65,
            preloaded_games={("base", 108, 1): _played_n("base", 108, 1, 8)},
        )
    # Progress load / resume probe: same rejection.
    path = tmp_path / "progress.jsonl"
    path.write_text(
        _progress_line("base", 108, 1, _played_n("base", 108, 1, 8)) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="außerhalb des Plans"):
        paired_series.PairedSeriesManager._load_progress_jsonl(path, plan_units=set(job.plan_units))
    # Parallel preload: same rejection.
    with pytest.raises(ValueError, match="außerhalb des Plans"):
        paired_comparison.parallel_window_player(
            tmp_path,
            series_id="paired-budget-2226",
            base_deck=SimpleNamespace(deck_id=BASE),  # type: ignore[arg-type]
            variant_deck=SimpleNamespace(deck_id=VARIANT),  # type: ignore[arg-type]
            opponents=[SimpleNamespace(deck_id=f"deck/opp{i}") for i in range(1, 8)],  # type: ignore[list-item]
            paths_by_deck_id={},
            seeds=list(range(100, 109)),
            tested_seats=list(range(8)),
            budget_pairs=65,
            look_every_pairs=65,
            workers=1,
            games_per_jvm=1,
            play_single=lambda arm, seed, seat: _played_n(arm, seed, seat, 8),  # type: ignore[return-value]
            preloaded={("base", 108, 1): _played_n("base", 108, 1, 8)},  # type: ignore[dict-item]
        )


def test_s1_live_final_preload_counts_agree_at_65(tmp_path: Path) -> None:
    preloaded = {
        (arm, seed, seat): _played_n(arm, seed, seat, 8)
        for seed, seat in paired_comparison.ordered_plan_units(
            list(range(100, 109)), list(range(8)), 65
        )
        for arm in ("base", "variant")
    }
    job = _job_n(tmp_path, 8, 65, preloaded_games=preloaded)
    assert job.pairs_attempted == 65
    view = job.to_dict()
    assert view["games_played"] == 130
    assert view["games_planned_max"] == 130
    assert len(view["plan_units"]) == 65  # type: ignore[arg-type]
    assert view["interim_comparison"]["pairs_completed"] == 65  # type: ignore[index]
    assert len(view["seed_pairs"]) == 65  # type: ignore[arg-type]

    final = paired_comparison.run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(100, 109)),
        tested_seats=list(range(8)),
        budget_pairs=65,
        look_every_pairs=65,
        opponent_ids=[f"deck/opp{i}" for i in range(1, 8)],
        play=lambda arm, seed, seat: _played_n(arm, seed, seat, 8),  # type: ignore[return-value]
    )
    assert final["pairs_completed"] == 65 and final["pairs_played"] == 65
    assert len(final["plan_units"]) == 65  # type: ignore[arg-type]
    assert final["plan_units"][-1] == [108, 0]  # type: ignore[index]
    # No expected identity was bound: UNKNOWN, never qualified.
    assert final["identity_acceptance"]["status"] == "UNKNOWN"  # type: ignore[index]
    assert final["identity_acceptance"]["eligible_for_qualified_acceptance"] is False  # type: ignore[index]


def test_s2_duplicate_game_id_across_keys_rejected(tmp_path: Path) -> None:
    job = _job(tmp_path)
    job._append_game_result("base", 1, 0, _played("base", 1, winners=[0]))  # type: ignore[arg-type]
    duplicate = _played("variant", 1, winners=[0])
    duplicate["exposure"]["game_id"] = "g-base-1-0"  # type: ignore[index]
    with pytest.raises(ValueError, match="Doppelte Spiel-ID"):
        job._append_game_result("variant", 1, 0, duplicate)  # type: ignore[arg-type]
    path = tmp_path / "progress.jsonl"
    path.write_text(
        _progress_line("base", 1, 0, _played("base", 1, winners=[0]))
        + "\n"
        + _progress_line("variant", 1, 0, duplicate)
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Doppelte Spiel-ID"):
        _load(path)


def test_s3_opponent_revision_and_hash_mismatch_censor() -> None:
    played = _played("base", 1, winners=[1])
    seats = played["exposure"]["seats"]  # type: ignore[index]
    seats[1]["revision_id"] = "opp1@other"  # type: ignore[index]
    seats[1]["deck_hash"] = "c" * 64  # type: ignore[index]
    credit, problem = paired_comparison.validate_played_game(
        played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        expected_opponent_revision_ids={OPP1: "opp1@1", OPP2: None},
        expected_opponent_deck_hashes={OPP1: "c" * 64, OPP2: "d" * 64},
    )
    assert (credit, problem) == (None, "OpponentRevisionMismatch")
    seats[1]["revision_id"] = "opp1@1"  # type: ignore[index]
    seats[1]["deck_hash"] = "e" * 64  # type: ignore[index]
    credit, problem = paired_comparison.validate_played_game(
        played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        expected_opponent_revision_ids={OPP1: "opp1@1", OPP2: None},
        expected_opponent_deck_hashes={OPP1: "c" * 64, OPP2: "d" * 64},
    )
    assert (credit, problem) == (None, "OpponentDeckHashMismatch")
    # Precon opponent without a revision, hash recorded and matching:
    # credit stands, qualified acceptance stays UNKNOWN (revision absent).
    seats[1]["deck_hash"] = "c" * 64  # type: ignore[index]
    seats[2]["deck_hash"] = "d" * 64  # type: ignore[index]
    credit, problem = paired_comparison.validate_played_game(
        played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        expected_opponent_revision_ids={OPP1: "opp1@1", OPP2: None},
        expected_opponent_deck_hashes={OPP1: "c" * 64, OPP2: "d" * 64},
    )
    assert (credit, problem) == (0.0, None)
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        expected_opponent_revision_ids={OPP1: "opp1@1", OPP2: None},
        expected_opponent_deck_hashes={OPP1: "c" * 64, OPP2: "d" * 64},
    )
    assert evidence["status"] == "UNKNOWN"
    assert "expected_opponent_revision_id" in evidence["missing"]  # type: ignore[operator]


@pytest.mark.parametrize(
    ("field", "value", "problem"),
    [
        ("engine_commit", "f" * 40, "EngineCommitMismatch"),
        ("bridge_jar_sha256", "f" * 64, "BridgeJarMismatch"),
        (
            "bridge_qualification_state",
            "BRIDGE_AHEAD_OF_QUALIFICATION",
            "BridgeQualificationMismatch",
        ),
        ("decision_policy", "policy-2", "DecisionPolicyMismatch"),
    ],
)
def test_s3_provenance_expected_vs_recorded(field: str, value: str, problem: str) -> None:
    played = _played("base", 1, winners=[1])
    played["exposure"]["bridge_qualification_state"] = "ALIGNED_WITH_SEALED_EPOCH"  # type: ignore[index]
    expected = {
        "expected_engine_commit": "a" * 40,
        "expected_bridge_jar_sha256": "b" * 64,
        "expected_bridge_qualification_state": "ALIGNED_WITH_SEALED_EPOCH",
        "expected_pilot": "Pilot 1.0.0",
        "expected_decision_policy": "policy-1",
    }
    played["exposure"][field] = value  # type: ignore[index]
    credit, found = paired_comparison.validate_played_game(
        played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        **expected,  # type: ignore[arg-type]
    )
    assert (credit, found) == (None, problem)
    # Uniformly wrong pilot is a mismatch too, not invisible variety.
    played = _played("base", 1, winners=[1])
    played["exposure"]["pilot"] = "Other 2.0.0"  # type: ignore[index]
    credit, found = paired_comparison.validate_played_game(
        played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        **expected,  # type: ignore[arg-type]
    )
    assert (credit, found) == (None, "PilotMismatch")
    # Foreign game id censors when the planned id is bound.
    credit, found = paired_comparison.validate_played_game(
        _played("base", 1, winners=[1]),
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        expected_game_id="paired-x-base-s1-t0",
    )
    assert (credit, found) == (None, "GameIdMismatch")


def test_s3_fully_bound_identity_is_verified_absent_is_unknown() -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        played = _played(arm, seed, seat, winners=[1])
        exposure = played["exposure"]  # type: ignore[assignment]
        exposure["game_id"] = f"paired-x-{arm}-s{seed}-t{seat}"  # type: ignore[index]
        exposure["bridge_qualification_state"] = "ALIGNED_WITH_SEALED_EPOCH"  # type: ignore[index]
        for row in exposure["seats"]:  # type: ignore[index,union-attr]
            row["revision_id"] = f"{row['deck_id']}@1"
            row["deck_hash"] = ("a" if row["deck_id"] == BASE else "b") * 64
            if row["deck_id"] == OPP1:
                row["deck_hash"] = "c" * 64
            if row["deck_id"] == OPP2:
                row["deck_hash"] = "d" * 64
        return played

    final = _run(
        player,
        series_id="paired-x",
        expected_revision_ids={"base": f"{BASE}@1", "variant": f"{VARIANT}@1"},
        expected_deck_hashes={"base": "a" * 64, "variant": "b" * 64},
        expected_opponent_revision_ids={OPP1: f"{OPP1}@1", OPP2: f"{OPP2}@1"},
        expected_opponent_deck_hashes={OPP1: "c" * 64, OPP2: "d" * 64},
        expected_engine_commit="a" * 40,
        expected_bridge_jar_sha256="b" * 64,
        expected_bridge_qualification_state="ALIGNED_WITH_SEALED_EPOCH",
        expected_pilot="Pilot 1.0.0",
        expected_decision_policy="policy-1",
    )
    assert final["pairs_completed"] == 2
    assert final["identity_acceptance"]["status"] == "VERIFIED"  # type: ignore[index]
    assert final["identity_acceptance"]["eligible_for_qualified_acceptance"] is True  # type: ignore[index]
    assert final["engine_pin_source"] == "recorded_differs_from_canonical"

    # Same games without any binding: credit, but UNKNOWN acceptance.
    unbound = _run(player)
    assert unbound["pairs_completed"] == 2
    assert unbound["identity_acceptance"]["status"] == "UNKNOWN"  # type: ignore[index]
    assert "expected_engine_commit" in unbound["identity_acceptance"]["missing"]  # type: ignore[index,operator]


def test_s3_failure_only_is_unknown_and_never_played(tmp_path: Path) -> None:
    failure = {"exposure": None, "failure_class": "EngineError"}
    evidence = paired_comparison.identity_evidence(failure, seat=0)
    assert evidence["status"] == "UNKNOWN" and evidence["missing"] == ["exposure"]
    job = _job(
        tmp_path,
    )
    job2 = paired_series.PairedSeriesJob(
        series_id="paired-failure-2226",
        data_folder=tmp_path,
        base_ref=BASE,
        variant_ref=VARIANT,
        base_deck=SimpleNamespace(deck_id=BASE),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(deck_id=VARIANT),  # type: ignore[arg-type]
        opponents=[SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)],  # type: ignore[list-item]
        paths_by_deck_id={},
        pod_name="test",
        seeds=[1, 2],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        threshold_pp=0.0,
        preloaded_games={("base", 1, 0): dict(failure), ("variant", 1, 0): dict(failure)},  # type: ignore[dict-item]
    )
    assert job2.pairs_attempted == 1
    assert job2.to_dict()["games_played"] == 0
    assert job is not None
    path = tmp_path / "progress.jsonl"
    path.write_text(
        _progress_line("base", 1, 0, {"exposure": None, "failure_class": 123}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="nicht fortsetzbar"):
        _load(path)


def test_s3_torn_non_record_tail_is_replayed(tmp_path: Path) -> None:
    job = _job(tmp_path)
    job._append_game_result("base", 1, 0, _played("base", 1, winners=[0]))  # type: ignore[arg-type]
    path = job.progress_file()
    with path.open("ab") as handle:
        handle.write(b"123")  # valid JSON, no record, no newline: torn
    assert list(_load(path)) == [("base", 1, 0)]
    job._ensure_progress_newline()
    job._append_game_result("variant", 1, 0, _played("variant", 1, winners=[0]))  # type: ignore[arg-type]
    assert sorted(_load(path)) == [("base", 1, 0), ("variant", 1, 0)]


def test_s3_mixed_bridge_qualification_and_live_mixed_provenance(tmp_path: Path) -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        played = _played(arm, seed, seat, winners=[1])
        played["exposure"]["bridge_qualification_state"] = (  # type: ignore[index]
            "ALIGNED_WITH_SEALED_EPOCH" if arm == "base" else "BRIDGE_AHEAD_OF_QUALIFICATION"
        )
        return played

    with pytest.raises(ValueError, match="mixed bridge qualification"):
        _run(player)
    job = _job(tmp_path)
    for seed in (1, 2):
        for arm in ("base", "variant"):
            job._live_games[(arm, seed, 0)] = player(arm, seed, 0)  # type: ignore[assignment]
    view = job.to_dict()
    # The differing variant games are censored live, never pooled.
    assert view["interim_comparison"]["pairs_completed"] == 0  # type: ignore[index]
    assert view["interim_comparison"]["pairs_censored"] == 2  # type: ignore[index]


def test_s3_export_entry_plan_units_and_legacy_unknown() -> None:
    from commander_lab.studio import deck_series

    raw: dict[str, object] = {
        "series_id": "paired-legacy-2226",
        "base_ref": BASE,
        "variant_ref": VARIANT,
        "status": "completed",
        "budget_pairs": 65,
        "tested_seats": list(range(8)),
        "seed_plan": {"first_seed": 100, "seeds_planned": 9, "player_count": 8},
        "result": {"pairs_completed": 65, "pairs_played": 65, "pairs_censored": 0},
    }
    entry = deck_series._entry(raw, deck_series.STATUS_COMPLETED)
    assert len(entry["plan_units"]) == 65  # type: ignore[arg-type]
    assert entry["plan_units"][-1] == [108, 0]  # type: ignore[index]
    assert entry["identity_acceptance"]["status"] == "UNKNOWN"  # type: ignore[index]
    assert entry["legacy_identity"] is True


def _fully_bound_played(
    arm: str = "base", seed: int = 1, seat: int = 0, winner: int = 1
) -> dict[str, object]:
    played = _played(arm, seed, seat, winners=[winner])
    exposure = played["exposure"]  # type: ignore[assignment]
    exposure["game_id"] = f"paired-x-{arm}-s{seed}-t{seat}"  # type: ignore[index]
    exposure["bridge_qualification_state"] = "ALIGNED_WITH_SEALED_EPOCH"  # type: ignore[index]
    for row in exposure["seats"]:  # type: ignore[index,union-attr]
        row["revision_id"] = f"{row['deck_id']}@1"
        row["deck_hash"] = {"deck/base": "a", "deck/variant": "b", OPP1: "c", OPP2: "d"}[
            row["deck_id"]
        ] * 64
    return played


def _fully_bound_kwargs(arm: str = "base") -> dict[str, object]:
    return {
        "expected_deck_id": BASE if arm == "base" else VARIANT,
        "expected_seed": 1,
        "expected_revision_id": f"{BASE if arm == 'base' else VARIANT}@1",
        "expected_deck_hash": ("a" if arm == "base" else "b") * 64,
        "expected_opponent_ids": list(OPPONENTS),
        "expected_opponent_revision_ids": {OPP1: f"{OPP1}@1", OPP2: f"{OPP2}@1"},
        "expected_opponent_deck_hashes": {OPP1: "c" * 64, OPP2: "d" * 64},
        "expected_engine_commit": "a" * 40,
        "expected_bridge_jar_sha256": "b" * 64,
        "expected_bridge_qualification_state": "ALIGNED_WITH_SEALED_EPOCH",
        "expected_pilot": "Pilot 1.0.0",
        "expected_decision_policy": "policy-1",
        "expected_game_id": "paired-x-base-s1-t0",
    }


def test_s3_incomplete_table_is_never_verified() -> None:
    # One planned opponent seat is absent from the recorded table: the
    # remaining rows matching their bindings must not verify the game.
    played = _fully_bound_played()
    seats = played["exposure"]["seats"]  # type: ignore[index]
    del seats[2]
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **_fully_bound_kwargs(),  # type: ignore[arg-type]
    )
    assert evidence["status"] != "VERIFIED"
    assert evidence["eligible_for_qualified_acceptance"] is False
    # No opponent set bound at all: also never VERIFIED.
    kwargs = _fully_bound_kwargs()
    del kwargs["expected_opponent_ids"]
    evidence = paired_comparison.identity_evidence(
        _fully_bound_played(),
        seat=0,
        **kwargs,  # type: ignore[arg-type]
    )
    assert evidence["status"] == "UNKNOWN"
    assert "expected_opponent_ids" in evidence["missing"]  # type: ignore[operator]


def test_s3_duplicate_seat_row_is_never_verified() -> None:
    played = _fully_bound_played()
    seats = played["exposure"]["seats"]  # type: ignore[index]
    seats.append(copy.deepcopy(seats[1]))
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **_fully_bound_kwargs(),  # type: ignore[arg-type]
    )
    assert evidence["status"] != "VERIFIED"
    assert evidence["eligible_for_qualified_acceptance"] is False
    assert "seat_rows" in evidence["mismatched"]  # type: ignore[operator]


def test_s3_reused_game_key_must_be_bound_to_verify() -> None:
    played = _fully_bound_played()
    played["source"] = "reused"
    played["game_key"] = "arbitrary-unbound-key"
    played["reused_from_game_id"] = "paired-x-base-s1-t0"
    # Self-consistent reuse record, but no expected game key from the plan:
    # never VERIFIED.
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **_fully_bound_kwargs(),  # type: ignore[arg-type]
    )
    assert evidence["status"] == "UNKNOWN"
    assert "expected_game_key" in evidence["missing"]  # type: ignore[operator]
    # Bound and matching: VERIFIED. Bound and different: MISMATCH, and the
    # credit validator censors it.
    kwargs = {**_fully_bound_kwargs(), "expected_game_key": "arbitrary-unbound-key"}
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **kwargs,  # type: ignore[arg-type]
    )
    assert evidence["status"] == "VERIFIED"
    kwargs = {**_fully_bound_kwargs(), "expected_game_key": "planned-key"}
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **kwargs,  # type: ignore[arg-type]
    )
    assert evidence["status"] == "MISMATCH"
    assert "game_key" in evidence["mismatched"]  # type: ignore[operator]
    credit, problem = paired_comparison.validate_played_game(
        played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        expected_game_id="paired-x-base-s1-t0",
        expected_game_key="planned-key",  # type: ignore[arg-type]
    )
    assert (credit, problem) == (None, "GameKeyMismatch")


def test_s3_legacy_series_final_stays_unknown_like_live() -> None:
    def player(arm: str, seed: int, seat: int) -> dict[str, object]:
        return _fully_bound_played(arm, seed, seat)

    final = _run(
        player,
        series_id="paired-x",
        identity_legacy=True,
        expected_revision_ids={"base": f"{BASE}@1", "variant": f"{VARIANT}@1"},
        expected_deck_hashes={"base": "a" * 64, "variant": "b" * 64},
        expected_opponent_revision_ids={OPP1: f"{OPP1}@1", OPP2: f"{OPP2}@1"},
        expected_opponent_deck_hashes={OPP1: "c" * 64, OPP2: "d" * 64},
        expected_engine_commit="a" * 40,
        expected_bridge_jar_sha256="b" * 64,
        expected_bridge_qualification_state="ALIGNED_WITH_SEALED_EPOCH",
        expected_pilot="Pilot 1.0.0",
        expected_decision_policy="policy-1",
    )
    assert final["pairs_completed"] == 2
    assert final["identity_acceptance"]["status"] == "UNKNOWN"  # type: ignore[index]
    assert final["identity_acceptance"]["legacy"] is True  # type: ignore[index]
    assert final["identity_acceptance"]["eligible_for_qualified_acceptance"] is False  # type: ignore[index]


def test_s3_missing_pilot_key_is_unknown_not_keyerror() -> None:
    played = _fully_bound_played()
    del played["exposure"]["pilot"]  # type: ignore[index,union-attr]
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **_fully_bound_kwargs(),  # type: ignore[arg-type]
    )
    assert evidence["status"] == "UNKNOWN"
    assert "pilot" in evidence["missing"]  # type: ignore[operator]
    credit, problem = paired_comparison.validate_played_game(
        played,
        seed=1,
        seat=0,
        deck_id=BASE,
        opponent_ids=OPPONENTS,
        expected_pilot="Pilot 1.0.0",
    )
    assert (credit, problem) == (0.0, None)


def test_s3_reused_without_both_game_ids_is_unknown_even_with_bound_key() -> None:
    # A plan-bound game key does not replace the game ids: absent ids are
    # missing evidence (None == None never agrees), never VERIFIED.
    kwargs = {**_fully_bound_kwargs(), "expected_game_key": "key-1"}
    for drop in (("reused_from_game_id", "game_id"), ("reused_from_game_id",), ("game_id",)):
        played = _fully_bound_played()
        played["source"] = "reused"
        played["game_key"] = "key-1"
        played["reused_from_game_id"] = "paired-x-base-s1-t0"
        if "game_id" in drop:
            del played["exposure"]["game_id"]  # type: ignore[index,union-attr]
        if "reused_from_game_id" in drop:
            del played["reused_from_game_id"]
        evidence = paired_comparison.identity_evidence(
            played,
            seat=0,
            **kwargs,  # type: ignore[arg-type]
        )
        assert evidence["status"] == "UNKNOWN", drop
        assert evidence["eligible_for_qualified_acceptance"] is False
        missing = evidence["missing"]
        assert isinstance(missing, list) and set(drop).issubset(missing)


def test_s3_wrong_tested_deck_or_seed_is_never_verified() -> None:
    # Review blocker on #2334: copied revision/hash bindings must not verify
    # a game whose tested seat holds another deck or whose seed differs.
    played = _fully_bound_played()
    seats = played["exposure"]["seats"]  # type: ignore[index]
    seats[0]["deck_id"] = "deck/WRONG"
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **_fully_bound_kwargs(),  # type: ignore[arg-type]
    )
    assert evidence["status"] == "MISMATCH"
    assert evidence["eligible_for_qualified_acceptance"] is False
    assert "deck_id" in evidence["mismatched"]  # type: ignore[operator]

    played = _fully_bound_played()
    played["exposure"]["seed"] = 999  # type: ignore[index]
    evidence = paired_comparison.identity_evidence(
        played,
        seat=0,
        **_fully_bound_kwargs(),  # type: ignore[arg-type]
    )
    assert evidence["status"] == "MISMATCH"
    assert evidence["eligible_for_qualified_acceptance"] is False
    assert "seed" in evidence["mismatched"]  # type: ignore[operator]

    # Unbound expected deck/seed: UNKNOWN, never VERIFIED.
    for dropped in ("expected_deck_id", "expected_seed"):
        kwargs = _fully_bound_kwargs()
        kwargs.pop(dropped, None)
        evidence = paired_comparison.identity_evidence(
            _fully_bound_played(),
            seat=0,
            **kwargs,  # type: ignore[arg-type]
        )
        assert evidence["status"] == "UNKNOWN"
        assert dropped in evidence["missing"]  # type: ignore[operator]


def _qualification_attempt(arm: str, seed: int, seat: int, fault: str) -> dict[str, object]:
    from typing import cast

    played = _fully_bound_played(arm, seed, seat)
    exposure = cast(dict[str, object], played["exposure"])
    if seed == 2 and arm == "variant":
        if fault == "ExposureAndFailure":
            played["failure_class"] = "Timeout"
        elif fault in ("CreditMismatch", "OverflowCredit"):
            rows = cast(list[dict[str, object]], exposure["seats"])
            rows[seat]["win_credit"] = 10**330 if fault == "OverflowCredit" else 1.0
        elif fault == "Timeout":
            return {"exposure": None, "failure_class": "Timeout"}
    if seed == 2 and arm == "base" and fault == "DuplicateGameId":
        original = "paired-x-base-s1-t0"
        exposure["game_id"] = original
        played.update(source="reused", game_key="same-origin", reused_from_game_id=original)
    return played


def _qualification_job(tmp_path: Path) -> paired_series.PairedSeriesJob:
    job = _job(tmp_path)
    job.series_id = "paired-x"
    job._real_engine_path = True  # enable the same bindings; no launch in this test
    job.base_ref = f"{BASE}@1"
    job.variant_ref = f"{VARIANT}@1"
    job.opponent_ids = [f"{deck}@1" for deck in OPPONENTS]
    job._expected_revision_ids = {"base": job.base_ref, "variant": job.variant_ref}
    job._expected_deck_hashes = {"base": "a" * 64, "variant": "b" * 64}
    job._expected_opponent_revision_ids = {OPP1: f"{OPP1}@1", OPP2: f"{OPP2}@1"}
    job._expected_opponent_deck_hashes = {OPP1: "c" * 64, OPP2: "d" * 64}
    job._expected_engine_commit = "a" * 40
    job._expected_bridge_jar_sha256 = "b" * 64
    job._expected_bridge_qualification_state = "ALIGNED_WITH_SEALED_EPOCH"
    job._expected_pilot = "Pilot 1.0.0"
    job._expected_decision_policy = "policy-1"
    job._expected_game_key_fn = lambda _arm, _seed, _seat: "same-origin"
    job.identity_plan.update(job._shared_expected_kwargs())
    return job


@pytest.mark.parametrize(
    "fault",
    ["", "ExposureAndFailure", "CreditMismatch", "OverflowCredit", "DuplicateGameId", "Timeout"],
)
def test_s4_only_complete_valid_pairs_can_support_acceptance(tmp_path: Path, fault: str) -> None:
    from typing import cast

    from commander_lab.studio import deck_series, simulate_export

    job = _qualification_job(tmp_path)

    def play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        return cast(paired_comparison.PlayedGame, _qualification_attempt(arm, seed, seat, fault))

    for seed, seat in ((1, 0), (2, 0)):
        for arm in ("base", "variant"):
            job._live_games[(arm, seed, seat)] = play(arm, seed, seat)
    interim, rows = job._build_live_paired_views()
    assert interim is not None
    looks: list[paired_comparison.LookSnapshot] = []
    final = _run(
        play,
        series_id=job.series_id,
        expected_game_keys=job._expected_game_key_fn,
        on_look=looks.append,
        **job._shared_expected_kwargs(),
    )
    result = cast(dict[str, object], final["identity_acceptance"])
    assert looks and looks[-1]["identity_acceptance"] == result
    assert interim["identity_acceptance"] == result
    assert result["eligible_for_qualified_acceptance"] is (not fault)
    assert result["pairs_accepted"] == (1 if fault else 2)
    assert result["games_checked"] == 4  # retained, including the rejected attempt
    expected_fault = "CreditMismatch" if fault == "OverflowCredit" else fault
    assert result["result_blockers"] == ([expected_fault] if expected_fault else [])
    assert [row["status"] for row in rows] == ["paired", "censored" if fault else "paired"]
    assert final["pairs_completed"] == (1 if fault else 2)
    saved = {
        "series_id": job.series_id,
        "base_ref": job.base_ref,
        "variant_ref": job.variant_ref,
        "opponent_ids": job.opponent_ids,
        "base_deck_id": BASE,
        "variant_deck_id": VARIANT,
        "budget_pairs": 2,
        "tested_seats": [0],
        "status": "completed",
        "result": final,
        "seed_plan": job.seed_plan,
        "identity_plan": job.identity_plan,
        "opponent_deck_ids": OPPONENTS,
    }
    entry = deck_series._entry(saved, deck_series.STATUS_COMPLETED)
    assert entry["identity_acceptance"] == result
    control = next(
        c
        for c in simulate_export._controls({}, entry, tmp_path, job.series_id)
        if c["key"] == "identity_acceptance"
    )
    assert control["status"] == ("UNKNOWN" if fault else "PASS")
    if expected_fault:
        assert expected_fault in str(control["detail"])


def test_s4_live_missing_counterpart_preserves_row_but_never_qualifies(tmp_path: Path) -> None:
    from typing import cast

    job = _qualification_job(tmp_path)
    job._live_games[("base", 1, 0)] = cast(
        paired_comparison.PlayedGame, _qualification_attempt("base", 1, 0, "")
    )
    interim, rows = job._build_live_paired_views()
    assert interim is not None
    assert interim["pairs_completed"] == 0
    assert [row["status"] for row in rows] == ["pending"]
    acceptance = cast(dict[str, object], interim["identity_acceptance"])
    assert acceptance["eligible_for_qualified_acceptance"] is False
    assert acceptance["result_blockers"] == ["MissingCounterpart"]
    assert acceptance["games_checked"] == 1


def test_s4_unreceipted_persisted_verdict_is_not_export_pass(tmp_path: Path) -> None:
    from typing import cast

    from commander_lab.studio import deck_series, simulate_export

    old_claim = {
        "status": "VERIFIED",
        "legacy": False,
        "games_checked": 4,
        "missing": [],
        "mismatched": [],
        "eligible_for_qualified_acceptance": True,
    }
    raw = {
        "series_id": "paired-x",
        "base_ref": BASE,
        "variant_ref": VARIANT,
        "budget_pairs": 2,
        "status": "completed",
        "result": {
            "identity_acceptance": old_claim,
            "pairs_completed": 1,
            "pairs_played": 2,
            "pairs_censored": 1,
        },
    }
    entry = deck_series._entry(raw, deck_series.STATUS_COMPLETED)
    acceptance = cast(dict[str, object], entry["identity_acceptance"])
    assert acceptance["status"] == "UNKNOWN"
    assert acceptance["eligible_for_qualified_acceptance"] is False
    assert old_claim["eligible_for_qualified_acceptance"] is True  # never rewrite original
    normalized = paired_series.PairedSeriesManager._normalize_disk_series(raw)
    assert normalized["identity_acceptance"] == acceptance
    control = next(
        c
        for c in simulate_export._controls({}, entry, tmp_path, "paired-x")
        if c["key"] == "identity_acceptance"
    )
    assert control["status"] == "UNKNOWN"


def test_s4_conflicting_receipt_and_cancelled_look_are_not_accepted(tmp_path: Path) -> None:
    from typing import cast

    job = _qualification_job(tmp_path)
    checked = {
        "status": "VERIFIED",
        "legacy": False,
        "games_checked": 2,
        "pairs_accepted": 1,
        "result_blockers": [],
        "missing": [],
        "mismatched": [],
        "eligible_for_qualified_acceptance": True,
    }
    look = {"identity_acceptance": checked, "pairs_completed": 1, "pairs_censored": 0}
    assert paired_comparison.read_result_identity_acceptance(look) == checked
    mismatched = {**look, "pairs_completed": 2}
    assert paired_comparison.read_result_identity_acceptance(mismatched)["status"] == "UNKNOWN"
    censored = {**look, "pairs_censored": 1}
    assert paired_comparison.read_result_identity_acceptance(censored)["status"] == "UNKNOWN"
    job._last_look = cast(paired_comparison.LookSnapshot, look)
    partial = job._partial_from_last_look()
    assert partial is not None
    acceptance = cast(dict[str, object], partial["identity_acceptance"])
    assert acceptance["eligible_for_qualified_acceptance"] is False
    assert checked["eligible_for_qualified_acceptance"] is True


@pytest.mark.parametrize(
    ("target", "field", "value", "reason"),
    [
        ("result", "pairs", [], "accepted_pair_rows"),
        ("row", "base_game_id", None, "accepted_pair_rows"),
        ("row", "base_credit", 10**330, "accepted_pair_rows"),
        ("row", "seat", False, "accepted_pair_rows"),
        ("row", "opponents", ["foreign"], "accepted_pair_rows"),
        ("result", "engine_commits", ["f" * 40], "engine_commits"),
        ("result", "bridge_jar_sha256s", ["f" * 64], "bridge_jar_sha256s"),
        ("result", "bridge_qualification_states", ["other"], "bridge_qualification_states"),
        ("result", "pilots", ["wrong-pilot"], "pilots"),
        ("result", "decision_policies", [], "decision_policies"),
        ("result", "status", "DECIDED", "terminal_result"),
        ("result", "stop_reason", "CANCELLED", "terminal_result"),
        ("result", "pairs_played", 3, "attempt_counts"),
        ("result", "games_failed_base", 1, "attempt_counts"),
        ("result", "games_failed_variant", False, "attempt_counts"),
        ("result", "failure_classes", {"base": {"Timeout": 1}, "variant": {}}, "failure_classes"),
        ("result", "plan_units", [[2, 0], [1, 0]], "plan_units"),
        ("result", "plan_units", [[True, 0], [2, 0]], "plan_units"),
        ("result", "partial", True, "terminal_result"),
        ("series", "identity_plan", {"legacy": True}, "legacy_identity"),
        ("series", "identity_plan", None, "legacy_identity"),
        ("series", "identity_plan", {"legacy": False}, "plan_units"),
        ("series", "plan_units", [[2, 0], [1, 0]], "plan_units"),
        ("series", "pairs_attempted", 3, "attempt_counts"),
        ("series", "series_id", "wrong", "receipt_bindings"),
        ("result", "seeds", [999], "receipt_bindings"),
        ("result", "seeds_completed", [999], "receipt_bindings"),
        ("result", "tested_seats", [False], "receipt_bindings"),
        ("result", "tested_seats", [999], "receipt_bindings"),
        ("series", "base_ref", f"{BASE}@10", "receipt_bindings"),
        ("series", "opponent_ids", ["wrong@1", "foreign@2"], "receipt_bindings"),
        ("series", "opponent_ids", None, "receipt_bindings"),
        (
            "result",
            "baseline_reuse",
            {
                "enabled": True,
                "reused_count": 1,
                "reused_games": [
                    {
                        "seed": 3333,
                        "seat": 0,
                        "source_game_id": "g",
                        "source_series_id": "s",
                        "game_key": "k",
                    }
                ],
            },
            "receipt_bindings",
        ),
        ("series", "variant_deck_id", "wrong", "receipt_bindings"),
        ("result", "base_deck_id", "deck/WRONG", "receipt_bindings"),
        ("row", "variant_game_id", "unrelated", "receipt_bindings"),
        ("result", "identity_bindings", None, "receipt_bindings"),
        ("result", "baseline_reuse", {"reused_games": [{}]}, "receipt_bindings"),
        *[
            ("plan", key, None, "receipt_bindings")
            for key in (
                "expected_revision_ids",
                "expected_deck_hashes",
                "expected_opponent_revision_ids",
                "expected_opponent_deck_hashes",
            )
        ],
    ],
)
def test_s4_stored_result_contradictions_block_every_surface(
    tmp_path: Path, target: str, field: str, value: object, reason: str
) -> None:
    from typing import cast

    from commander_lab.studio import deck_series, simulate_export

    job = _qualification_job(tmp_path)
    final = _run(
        _fully_bound_played,
        series_id=job.series_id,
        expected_game_keys=job._expected_game_key_fn,
        **job._shared_expected_kwargs(),
    )
    saved = {
        "series_id": job.series_id,
        "base_ref": job.base_ref,
        "variant_ref": job.variant_ref,
        "opponent_ids": job.opponent_ids,
        "base_deck_id": BASE,
        "variant_deck_id": VARIANT,
        "budget_pairs": 2,
        "tested_seats": [0],
        "status": "completed",
        "result": final,
        "identity_plan": job.identity_plan,
        "opponent_deck_ids": OPPONENTS,
        "seed_plan": job.seed_plan,
    }
    control_row = deck_series._entry(saved, deck_series.STATUS_COMPLETED)
    positive = cast(dict[str, object], control_row["identity_acceptance"])
    assert positive["eligible_for_qualified_acceptance"] is True
    assert paired_series.PairedSeriesManager._normalize_disk_series(saved)[
        "identity_acceptance"
    ] == (positive)
    job.status = "completed"
    job.pairs_attempted = 2
    job.result = cast(paired_comparison.PairedComparison, final)
    assert job.to_dict(live=False)["identity_acceptance"] == positive
    if target == "row":
        pairs = cast(list[dict[str, object]], final["pairs"])
        if field == "base_game_id":
            value = pairs[0]["variant_game_id"]  # same proved game cannot serve both arms
        raw = {
            **saved,
            "result": {**final, "pairs": [{**pairs[0], field: value}, *pairs[1:]]},
        }
    elif target == "plan":
        plan = dict(job.identity_plan)
        del plan[field]
        raw = {**saved, "identity_plan": plan}
    elif target == "result":
        raw = {**saved, "result": {**final, field: value}}
    else:
        raw = {**saved, field: value}
    entry = deck_series._entry(raw, deck_series.STATUS_COMPLETED)
    normalized = paired_series.PairedSeriesManager._normalize_disk_series(raw)
    acceptance = cast(dict[str, object], entry["identity_acceptance"])
    assert acceptance["status"] == "UNKNOWN"
    assert acceptance["eligible_for_qualified_acceptance"] is False
    assert reason in cast(list[str], acceptance["missing"])
    assert normalized["identity_acceptance"] == acceptance
    persisted_result = cast(dict[str, object], normalized["result"])
    assert persisted_result["identity_acceptance"] == acceptance
    assert cast(dict[str, object], final["identity_acceptance"]) == positive
    control = next(
        c
        for c in simulate_export._controls({}, entry, tmp_path, job.series_id)
        if c["key"] == "identity_acceptance"
    )
    assert control["status"] == "UNKNOWN"
    assert reason in str(control["detail"])


@pytest.mark.parametrize("status", ["pending", "running", "cancelled", "interrupted"])
def test_s4_interrupted_live_results_keep_diagnostic_rows(tmp_path: Path, status: str) -> None:
    from typing import cast

    job = _qualification_job(tmp_path)
    job.status = status
    expected_seeds = (1,) if status == "pending" else (1, 2)
    for seed in expected_seeds:
        seat = 0
        for arm in ("base", "variant"):
            job._live_games[(arm, seed, seat)] = cast(
                paired_comparison.PlayedGame, _fully_bound_played(arm, seed, seat)
            )
    interim, rows = job._build_live_paired_views()
    assert interim is not None
    assert interim["pairs_completed"] == len(expected_seeds)
    assert [row["status"] for row in rows] == ["paired"] * len(expected_seeds)
    acceptance = cast(dict[str, object], interim["identity_acceptance"])
    assert acceptance["games_checked"] == 2 * len(expected_seeds)
    assert acceptance["eligible_for_qualified_acceptance"] is (status == "running")
    assert job.to_dict()["identity_acceptance"] == acceptance
    if status == "pending":
        stored = cast(dict[str, object], job.to_dict(live=False)["identity_acceptance"])
        assert stored["eligible_for_qualified_acceptance"] is False
        assert acceptance["status"] == stored["status"] == "UNKNOWN"


@pytest.mark.parametrize("cancelled", [False, True])
def test_s4_actual_run_persists_terminal_classification_before_publish(
    tmp_path: Path, cancelled: bool
) -> None:
    from typing import cast

    from commander_lab.studio import deck_series, simulate_export

    job = _qualification_job(tmp_path)
    writes: list[tuple[str, dict[str, object]]] = []

    def capture(_path: Path, payload: dict[str, object]) -> None:
        writes.append((job.status, copy.deepcopy(payload)))

    def play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        if cancelled:
            raise paired_series.SeriesCancelledError("synthetic cancellation")
        return cast(paired_comparison.PlayedGame, _fully_bound_played(arm, seed, seat))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(job, "series_file", lambda: tmp_path / "synthetic.paired.json")
        patch.setattr(job, "_write_lock", lambda: None)
        patch.setattr(job, "_release_lock", lambda: None)
        patch.setattr(job, "_ensure_progress_newline", lambda: None)
        patch.setattr(paired_series, "_write_json_atomic", capture)
        patch.setattr(paired_series, "header_pilot_fingerprint", lambda: "synthetic-fp")
        patch.setattr(
            paired_comparison,
            "parallel_window_player",
            lambda *args, **kwargs: paired_comparison.WindowPlayer(play, []),
        )
        job.run()

    old_status_during_write, persisted = writes[-1]
    expected_status = "cancelled" if cancelled else "completed"
    expected_verdict = "UNKNOWN" if cancelled else "VERIFIED"
    assert old_status_during_write == "running"
    assert persisted["status"] == job.status == expected_status
    acceptance = cast(dict[str, object], persisted["identity_acceptance"])
    assert acceptance["status"] == expected_verdict
    assert acceptance["eligible_for_qualified_acceptance"] is not cancelled
    normalized = paired_series.PairedSeriesManager._normalize_disk_series(persisted)
    assert normalized["identity_acceptance"]["status"] == expected_verdict  # type: ignore[index]
    entry = deck_series._entry(persisted, deck_series.series_status(persisted))
    assert entry["identity_acceptance"]["status"] == expected_verdict  # type: ignore[index]
    control = next(
        c
        for c in simulate_export._controls({}, entry, tmp_path, job.series_id)
        if c["key"] == "identity_acceptance"
    )
    assert control["status"] == ("UNKNOWN" if cancelled else "PASS")


def test_stored_reused_baseline_requires_matching_origin(tmp_path: Path) -> None:
    job = _qualification_job(tmp_path)

    def play(arm: str, seed: int, seat: int) -> dict[str, object]:
        game = _fully_bound_played(arm, seed, seat)
        if arm == "base" and seed == 1:
            game["exposure"]["game_id"] = "previous-game"  # type: ignore[index]
            game.update(
                source="reused",
                game_key="same-origin",
                reused_from_series_id="previous-series",
                reused_from_game_id="previous-game",
            )
        return game

    final = _run(
        play,
        series_id=job.series_id,
        expected_game_keys=job._expected_game_key_fn,
        **job._shared_expected_kwargs(),
    )
    source = {
        "seed": 1,
        "seat": 0,
        "source_series_id": "previous-series",
        "source_game_id": "previous-game",
        "game_key": "same-origin",
    }
    final["baseline_reuse"] = {"enabled": True, "reused_count": 1, "reused_games": [source]}
    job.status = "completed"
    job.pairs_attempted = 2
    job.result = final  # type: ignore[assignment]
    assert job.to_dict(live=False)["identity_acceptance"]["status"] == "VERIFIED"
    for field in ("source_game_id", "source_series_id", "game_key", "seed", "seat"):
        original = source[field]
        source[field] = "unrelated"
        assert job.to_dict(live=False)["identity_acceptance"]["status"] == "UNKNOWN"
        source[field] = original
    del final["baseline_reuse"]
    assert job.to_dict(live=False)["identity_acceptance"]["status"] == "UNKNOWN"


def test_a_futility_stop_keeps_its_identity_only_as_the_plan_allows(tmp_path: Path) -> None:
    """#2490: a planned early end is a terminal result; a claimed one without its rule is not."""
    from commander_lab.studio.look_design import exact_design

    design = exact_design(5.0)
    job = _qualification_job(tmp_path)
    budget, every, seeds = 400, 40, list(range(1, 401))

    def play(arm: str, seed: int, seat: int) -> dict[str, object]:
        # every tenth pair differs, once for each side in turn: an even matchup
        wins = {"base": seed % 20 == 0, "variant": seed % 20 == 10}[arm]
        return _fully_bound_played(arm, seed, seat, winner=0 if wins else 1)

    units = paired_comparison.ordered_plan_units(seeds, [0], budget)
    final = paired_comparison.run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=seeds,
        tested_seats=[0],
        budget_pairs=budget,
        look_every_pairs=every,
        opponent_ids=OPPONENTS,
        play=play,  # type: ignore[arg-type]
        series_id=job.series_id,
        expected_game_keys=job._expected_game_key_fn,
        look_design=design,
        **job._shared_expected_kwargs(),  # type: ignore[arg-type]
    )
    assert final["stop_reason"] == "FUTILITY"
    played = final["pairs_played"]
    assert every <= played < budget and played % every == 0
    plan = {
        **job.seed_plan,
        "first_seed": 1,
        "last_seed": budget,
        "seeds_planned": budget,
        "look_design": design.to_dict(),
    }
    saved: dict[str, object] = {
        "series_id": job.series_id,
        "base_ref": job.base_ref,
        "variant_ref": job.variant_ref,
        "opponent_ids": job.opponent_ids,
        "base_deck_id": BASE,
        "variant_deck_id": VARIANT,
        "budget_pairs": budget,
        "look_every_pairs": every,
        "tested_seats": [0],
        "status": "completed",
        "result": final,
        "identity_plan": {**job.identity_plan, "plan_units": [list(unit) for unit in units]},
        "opponent_deck_ids": OPPONENTS,
        "seed_plan": plan,
    }

    def read(**change: object) -> dict[str, object]:
        return paired_comparison.read_stored_series_identity_acceptance(
            {**saved, **change}, counts_as_result=True
        )

    accepted = read()
    assert accepted["status"] == "VERIFIED", accepted.get("missing")
    assert accepted["eligible_for_qualified_acceptance"] is True
    recorded = final["look_design"]  # type: ignore[typeddict-item]
    for change in (
        {"seed_plan": {k: v for k, v in plan.items() if k != "look_design"}},  # an old series
        {"seed_plan": {**plan, "look_design": {"id": "obf_exact_v1", "futility": None}}},
        {"look_every_pairs": every + 1},  # not one of its looks
        {"result": {**final, "look_design": {**recorded, "futility_power": 0.5}}},
        {"result": {**final, "look_design": None}},
        {"result": {**final, "pairs": [{**p, "seed": 1} for p in final["pairs"]]}},
        {
            "result": {
                **final,
                "pairs": [
                    {**p, "seed": (10, 11, 12, 13, True, False)[i % 6]}
                    for i, p in enumerate(final["pairs"])
                ],
            }
        },
        {
            "result": {
                **final,
                "pairs": [
                    {**p, "seed": 1 if i == 0 else f"seed-{i}"}
                    for i, p in enumerate(final["pairs"])
                ],
            }
        },
    ):
        refused = read(**change)
        assert refused["status"] == "UNKNOWN" and "terminal_result" in refused["missing"]  # type: ignore[operator]
        assert refused["eligible_for_qualified_acceptance"] is False
