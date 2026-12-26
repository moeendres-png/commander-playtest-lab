"""Variant games copied from the base game (#2523): when, how they are marked, when they fall.

The decks are synthetic apart from the two swapped cards; the fake pool writes real game logs, so
the rule reads what it reads in production.
"""

from __future__ import annotations

import gzip
import json
from collections.abc import Callable
from pathlib import Path

import pytest

from commander_lab.models import RulesDeckInput
from commander_lab.studio import derived_games, paired_comparison, paired_series
from commander_lab.studio.derived_games import SwapRule, swap_rule, transcript_if_untouched
from commander_lab.studio.games import games_folder

OUT = "Angel of Finality"
IN = "Mulldrifter"
FILL = tuple(f"Filler {n:02d}" for n in range(98))
RULE = SwapRule((OUT,), (IN,), True)
SEARCH = ["stack ability (Search your library for a basic land card, then shuffle.)"]


def _deck(deck_id: str, *cards: str) -> RulesDeckInput:
    main = (*cards, *FILL)[:99]
    return RulesDeckInput(
        deck_id=deck_id, name=deck_id, commander_names=("Test Boss",), mainboard=main
    )


def _frame(prompt: str = "Priority", **changes: object) -> dict[str, object]:
    frame: dict[str, object] = {
        "kind": "frame", "turn": 3, "seat": 0, "decision_class": "priority", "prompt": prompt,
        "chosen": ["Pass"], "stack": [], "players": [],
    }  # fmt: skip
    if prompt != "Priority":
        frame["decision_class"] = "target"
    return frame | changes


def _shuffle(turn: int, player: str = "P1") -> dict[str, object]:
    return {"type": "LIBRARY_SHUFFLED", "turn": turn, "target_player": player}


def _write(
    path: Path,
    *frames: dict[str, object],
    events: tuple[dict[str, object], ...] = (_shuffle(1), _shuffle(1, "P2")),
    sha: str = "same",
    winner: int = 0,
    seed: int = 1,
    decks: tuple[str, ...] = ("x/base", "x/o1"),
    status: str = "finished",
) -> Path:
    header = {
        "kind": "header", "schema": "studio-game-log-1", "game_id": path.name.split(".")[0],
        "seed": seed, "engine_commit": "a" * 40, "pilot": "P 1", "decision_policy": "p",
        "note": OUT,  # the header names decks and never counts as a card in play
        "seats": [
            {"seat": i, "deck_id": deck, "commanders": ["C"]} for i, deck in enumerate(decks)
        ],
    }  # fmt: skip
    result = {
        "kind": "result", "status": status, "winner_seats": [winner],
        "semantic_transcript_sha256": sha, "event_log": list(events),
    }  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.writelines(json.dumps(line) + "\n" for line in (header, *frames, result))
    return path


# --- the rule on one log ------------------------------------------------------------------


@pytest.mark.parametrize(
    "frames",
    [
        [_frame()],
        [_frame("Select up to one card to PUT on the BOTTOM of your library (Scry)")],
        [_frame("Select a card to discard"), _frame("Select a card from your graveyard")],
        [_frame("Put a card from your hand onto the battlefield?")],
        [_frame(seat=1, stack=["ability (Look at the top card of your library.)"])],
        [_frame(seat=1, prompt="Search their library for a basic land card?")],
    ],
)
def test_a_game_without_the_replaced_card_can_be_copied(
    tmp_path: Path, frames: list[dict[str, object]]
) -> None:
    log = _write(tmp_path / "g.jsonl.gz", *frames)
    assert transcript_if_untouched(log, 0, RULE) == "same"


@pytest.mark.parametrize(
    "frames",
    [
        [_frame(players=[{"hand": [{"name": OUT}]}])],
        [_frame(seat=1, stack=[OUT.upper()])],
        [_frame("Select a creature card")],
        [_frame("Select an Aura or Equipment card")],
        [_frame("Select a creature or land card")],
        [_frame("Put a nonland permanent card from among revealed cards onto the battlefield?")],
        [_frame("Select a card to put into your hand")],
        [_frame(seat=1, stack=["ability (Look at the top four cards of that player's library.)"])],
    ],
)
def test_a_game_that_may_have_shown_the_replaced_card_is_played(
    tmp_path: Path, frames: list[dict[str, object]]
) -> None:
    log = _write(tmp_path / "g.jsonl.gz", *frames)
    assert transcript_if_untouched(log, 0, RULE) is None


def test_the_replaced_card_in_the_event_log_alone_is_enough_to_play(tmp_path: Path) -> None:
    milled = {"type": "ZONE_CHANGE", "turn": 4, "target_name": OUT}
    log = _write(tmp_path / "g.jsonl.gz", _frame(), events=(_shuffle(1), milled))
    assert transcript_if_untouched(log, 0, RULE) is None


def test_an_own_shuffle_needs_a_logged_search_for_lands(tmp_path: Path) -> None:
    search = _frame("Select a basic land card", turn=5, stack=SEARCH)
    log = tmp_path / "g.jsonl.gz"
    shuffles = (_shuffle(1), _shuffle(5), _shuffle(6, "P2"))
    _write(log, search, events=shuffles)
    assert transcript_if_untouched(log, 0, RULE) == "same"
    # a swapped land, or a card of unknown type, changes what a land search offers
    assert transcript_if_untouched(log, 0, SwapRule((OUT,), (IN,), False)) is None
    _write(log, _frame(), events=shuffles)
    assert transcript_if_untouched(log, 0, RULE) is None
    # each mulligan shuffles once more before play, nothing else does
    twice = (_shuffle(1), _shuffle(1))
    _write(log, _frame(), events=twice)
    assert transcript_if_untouched(log, 0, RULE) is None
    mulligan = _frame("Keep or mulligan", decision_class="mulligan", chosen=["Take mulligan"])
    _write(log, mulligan, events=twice)
    assert transcript_if_untouched(log, 0, RULE) == "same"


def test_an_unfinished_missing_or_broken_log_is_never_copied(tmp_path: Path) -> None:
    assert transcript_if_untouched(tmp_path / "none.jsonl.gz", 0, RULE) is None
    log = _write(tmp_path / "g.jsonl.gz", _frame(), status="failed")
    assert transcript_if_untouched(log, 0, RULE) is None
    _write(log, _frame(), sha="")
    assert transcript_if_untouched(log, 0, RULE) is None
    log.write_bytes(log.read_bytes()[:40])
    assert transcript_if_untouched(log, 0, RULE) is None
    assert derived_games.played_transcript(log) is None


def test_both_faces_and_both_spellings_of_a_name_are_looked_for() -> None:
    markers = SwapRule(("Lim-Dûl // Back Side",), (), True).markers
    assert {"back side", "lim-dûl", "lim-d\\u00fbl"} <= set(markers)


# --- the rule on two decks ----------------------------------------------------------------


def test_only_a_small_swap_with_equal_plans_gets_a_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    base = _deck("x/base", OUT)
    assert swap_rule(base, _deck("x/var", IN)) == RULE
    assert swap_rule(base, _deck("x/var", "Forest")) == SwapRule((OUT,), ("Forest",), False)
    unknown = swap_rule(base, _deck("x/var", "No Such Card"))
    assert isinstance(unknown, SwapRule) and not unknown.lands_untouched
    assert "Kontrolllauf" in str(swap_rule(base, _deck("x/var", OUT)))
    many = base.model_copy(
        update={"mainboard": tuple(f"New {n}" for n in range(5)) + base.mainboard[5:]}
    )
    assert "5 verschiedene Plätze" in str(swap_rule(base, many))
    other = base.model_copy(update={"commander_names": ("Other Boss",)})
    assert "Commander" in str(swap_rule(base, other))

    plan = derived_games.derive_deck_plan

    class _Plan:
        def __init__(self, deck: RulesDeckInput, key_cards: list[str]) -> None:
            self.fields = plan(deck).as_dict() | {"key_cards": key_cards}

        def as_dict(self) -> dict[str, object]:
            return self.fields

    variant = _deck("x/var", IN)
    keys = {"x/base": [OUT, "Filler 01"], "x/var": [IN, "Filler 01"]}
    monkeypatch.setattr(derived_games, "derive_deck_plan", lambda d: _Plan(d, keys[d.deck_id]))
    assert swap_rule(base, variant) == RULE
    keys["x/var"] = [IN, "Filler 02"]  # the plan moved on to another card
    assert "Spielpläne" in str(swap_rule(base, variant))


# --- a series on the pool -----------------------------------------------------------------

#: Seeds whose base game shows the replaced card.
SHOWN = {4, 9}


class _Pool:
    """Plays every task by writing its log, the games offered ahead included; ``odd`` variant
    games differ from their base game."""

    def __init__(self, folder: Path, odd: Callable[[int], bool]) -> None:
        self.folder = folder
        self.odd = odd
        self.played: list[str] = []
        self.ahead: list[str] = []

    def run(self, tasks, *, on_done, record, on_played=None, should_cancel=None, ahead=()):  # type: ignore[no-untyped-def]  # fmt: skip
        for task in tasks:
            stored = record.results().get(task.game_id)
            on_done(task, stored if stored is not None else self._play(task, record))
        for task in ahead:
            if task.game_id not in record.results():
                self.ahead.append(task.task_id)
                self._play(task, record)

    def _play(self, task, record) -> dict[str, object]:  # type: ignore[no-untyped-def]
        arm, seed_text, _seat = task.task_id.split(":")
        seed = int(seed_text)
        differs = arm == "variant" and (seed in SHOWN or self.odd(seed))
        sha = f"{seed}{'v' if differs else ''}"
        seat = int(_seat)
        table = (
            ("x/o1", f"x/{'base' if arm == 'base' else 'var'}")
            if seat == 1
            else (
                f"x/{'base' if arm == 'base' else 'var'}",
                "x/o1",
            )
        )
        log = _write(
            self.folder / f"{task.game_id}.jsonl.gz",
            _frame(stack=[OUT] if arm == "base" and seed in SHOWN else []),
            sha=sha,
            winner=int(seed % 2 == 0) ^ int(differs),
            seed=seed,
            decks=table,
        )
        self.played.append(task.task_id)
        summary = {
            "game_id": task.game_id,
            "status": "finished",
            "log": str(log),
            "semantic_transcript_sha256": sha,
        }
        record.record(task.game_id, summary)
        return summary

    def summary(self) -> dict[str, object]:
        return {}

    def close(self) -> None:
        pass


def _series(
    tmp_path: Path,
    *,
    odd: Callable[[int], bool] = lambda seed: False,
    look: int = 8,
    looks: list[paired_comparison.LookSnapshot] | None = None,
    **changes: object,
) -> tuple[paired_comparison.PairedComparison, _Pool, dict[tuple[str, int, int], object]]:
    tmp_path.mkdir(exist_ok=True)
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"jar")
    decks = {"base": _deck("x/base", OUT), "var": _deck("x/var", IN), "o1": _deck("x/o1", "Z")}
    for name in decks:
        tmp_path.joinpath(f"{name}.json").write_text(name, encoding="utf-8")
    pool = _Pool(games_folder(tmp_path), odd)
    stored: dict[tuple[str, int, int], object] = {}
    plan = {"seeds": list(range(1, 25)), "tested_seats": [0], "budget_pairs": 24}
    options: dict[str, object] = {
        "series_id": "d", "base_deck": decks["base"], "variant_deck": decks["var"],
        "opponents": [decks["o1"]], "look_every_pairs": look, "workers": 2, "games_per_jvm": 5,
        "paths_by_deck_id": {f"x/{name}": tmp_path / f"{name}.json" for name in decks},
        "pool": pool, "command": ("java", "-jar", str(jar), "full-game"),
        "on_game_result": lambda arm, seed, seat, game: stored.update({(arm, seed, seat): game}),
    }  # fmt: skip
    player = paired_comparison.parallel_window_player(tmp_path, **plan, **(options | changes))  # type: ignore[arg-type]
    result = paired_comparison.run_comparison_series(
        base_deck_id="x/base", variant_deck_id="x/var", opponent_ids=["x/o1"], series_id="d",
        look_every_pairs=look, play=player, **plan,  # type: ignore[arg-type]
        on_look=None if looks is None else looks.append,
        on_reset_look=None if looks is None else looks.clear,
    )  # fmt: skip
    return result, pool, stored


def _figures(result: paired_comparison.PairedComparison) -> list[object]:
    keys = ("status", "stop_reason", "difference_pp", "difference_ci95_pp", "looks_used", "seeds")
    pairs = [(p["seed"], p["base_credit"], p["variant_credit"]) for p in result["pairs"]]
    return [*(result[key] for key in keys), pairs]  # type: ignore[literal-required]


def test_copied_games_change_no_figure_and_are_marked(tmp_path: Path) -> None:
    full, all_games, _ = _series(tmp_path / "off", derive_games=False)
    result, pool, stored = _series(tmp_path / "on")
    assert _figures(result) == _figures(full)
    assert len(all_games.played) == 48 and full["derived_games"] is None
    # 22 of 24 base games never show the card: the 1st, 11th and 21st of them are played
    assert result["derived_games"] == {
        "enabled": True, "disabled_reason": None, "derived_count": 19, "total_variant_games": 24,
        "spot_check_every": 10, "spot_checks_verified": 3, "spot_checks_failed": 0,
        "refuted_by_game_id": None, "refuted_reason": None,
    }  # fmt: skip
    played = [int(task.split(":")[1]) for task in pool.played if task.startswith("variant")]
    assert sorted(played) == [1, 4, 9, 13, 23]
    marked = [pair["seed"] for pair in result["pairs"] if pair.get("variant_source") == "derived"]
    assert sorted([*marked, *played]) == list(range(1, 25))
    # a copy is no stored game, and a result with copies is never accepted as fully played
    assert {seed for arm, seed, _ in stored if arm == "variant"} == set(played)
    acceptance = result["identity_acceptance"]
    assert acceptance["eligible_for_qualified_acceptance"] is False
    assert "played_game" in acceptance["missing"]  # type: ignore[operator]
    assert any("19 von 24" in warning for warning in result["warnings"])


def test_only_variant_games_that_are_needed_are_played_ahead(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tests.unit.test_studio_derived_games.SHOWN", {14, 23})
    result, pool, _ = _series(tmp_path, look=12)
    # the first window plays the base games 13 to 20 ahead; only number 14 showed the card
    assert pool.ahead == [*(f"base:{seed}:0" for seed in range(13, 21)), "variant:14:0"]
    assert len(pool.played) == len(set(pool.played))
    assert result["derived_games"]["spot_checks_verified"] == 3  # type: ignore[index]


@pytest.mark.parametrize("wrong", [1, 13])
def test_one_different_repeat_plays_every_game(tmp_path: Path, wrong: int) -> None:
    """Seed 1 is repeated in the first window, seed 13 after copies were already counted."""
    odd = lambda seed: seed in {wrong, 2, 3}  # noqa: E731 - 2 and 3 would have been copied wrongly
    full, _, _ = _series(tmp_path / "off", odd=odd, derive_games=False)
    result, pool, _ = _series(tmp_path / "on", odd=odd)
    assert _figures(result) == _figures(full)
    assert sorted(pool.played) == sorted(set(pool.played)) and len(pool.played) == 48
    summary = result["derived_games"]
    assert summary is not None
    assert summary["derived_count"] == 0 and summary["spot_checks_failed"] == 1
    assert summary["refuted_by_game_id"] == f"d-variant-s{wrong}-t0"
    assert any("verworfen" in warning for warning in result["warnings"])


def test_a_resumed_series_finds_a_wrong_copy_again(tmp_path: Path) -> None:
    odd = lambda seed: seed == 13  # noqa: E731
    result, _, stored = _series(tmp_path, odd=odd)
    assert result["derived_games"]["spot_checks_failed"] == 1  # type: ignore[index]
    kept = {key: game for key, game in stored.items() if key[1] >= 9}  # cut after the finding
    resumed, pool, _ = _series(tmp_path, odd=odd, preloaded=kept)
    assert _figures(resumed) == _figures(result)
    assert resumed["derived_games"]["derived_count"] == 0  # type: ignore[index]
    assert pool.played == []  # the journal of the series still holds every game


def test_a_resumed_series_copies_again(tmp_path: Path) -> None:
    result, _, stored = _series(tmp_path)
    resumed, pool, _ = _series(tmp_path, preloaded=stored)
    assert _figures(resumed) == _figures(result)
    # the repeats of the first run count first, so two later games are repeated in addition
    assert sorted(pool.played) == ["variant:11:0", "variant:22:0"]
    assert resumed["derived_games"]["derived_count"] == 17  # type: ignore[index]
    assert resumed["derived_games"]["spot_checks_verified"] == 5  # type: ignore[index]


def test_the_switch_and_a_refused_pair_of_decks_play_every_game(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    same = _deck("x/var", OUT)
    result, pool, _ = _series(tmp_path / "same", variant_deck=same)
    assert len(pool.played) == 48
    assert result["derived_games"]["enabled"] is False  # type: ignore[index]
    assert "Kontrolllauf" in str(result["derived_games"]["disabled_reason"])  # type: ignore[index]
    monkeypatch.setenv(derived_games.DERIVE_GAMES_ENV, "0")
    result, pool, _ = _series(tmp_path / "env")
    assert len(pool.played) == 48 and result["derived_games"] is None


@pytest.mark.parametrize(
    "prompt",
    [
        "Search your library for a creature or a land card",
        "Search your library for a basic land card and a creature",
        "Search your library for a basic land card or Equipment",
        "Select an enchantment or artifact or a basic land card",
        "Search your library for a nonland permanent or a land card",
        "Search your library for a card, then discard a card",
        "Search your library for a card that shares a type with a card from your hand",
        "Choose a card from your graveyard or library",
        "Look at the top 3 cards of your library, put one into your hand and discard the rest",
    ],
)
def test_adversarial_mixed_and_library_prompts_are_never_copied(
    tmp_path: Path, prompt: str
) -> None:
    log = _write(tmp_path / "adv.jsonl.gz", _frame(prompt))
    assert transcript_if_untouched(log, 0, RULE) is None


@pytest.mark.parametrize(
    "prompt",
    [
        "Search your library for a basic land card",
        "Select a Forest or Island card",
        "Select up to two basic land cards, put them onto the battlefield tapped, then shuffle.",
        "Select a basic land card, reveal it, put it into your hand",
    ],
)
def test_land_only_prompts_still_copy_when_lands_are_untouched(tmp_path: Path, prompt: str) -> None:
    log = _write(tmp_path / "land.jsonl.gz", _frame(prompt))
    assert transcript_if_untouched(log, 0, RULE) == "same"


@pytest.mark.parametrize(
    "frame",
    [
        _frame(seat=1, prompt="Search target opponent's library for a creature card"),
        _frame(seat=1, prompt="Search P1's library for a card"),
        _frame(seat=1, stack=["Exile the top card of each opponent's library"]),
        _frame(seat=1, stack=["Target player mills ten cards"]),
        _frame(seat=1, stack=["Put the top card of target player's library into their graveyard"]),
        _frame(
            seat=1, stack=["Target player puts the top card of their library into their graveyard"]
        ),
        _frame(seat=1, prompt="Select a card to exile face down", source="Gonti, Lord of Luxury"),
    ],
)
def test_opponent_library_or_face_down_exile_frames_prevent_copying(
    tmp_path: Path, frame: dict[str, object]
) -> None:
    log = _write(tmp_path / "opp.jsonl.gz", frame)
    assert transcript_if_untouched(log, 0, RULE) is None


@pytest.mark.parametrize(
    "frame",
    [
        _frame(seat=1, stack=["Exile target player's graveyard."]),
        _frame(seat=1, stack=["Each player exiles a card from their graveyard."]),
        _frame(
            seat=1,
            prompt="Select up to one nonbasic land",
            stack=[
                "Destroy up to one target nonbasic land. Its controller may search their "
                "library for a basic land card, put it onto the battlefield, then shuffle."
            ],
        ),
    ],
)
def test_frames_that_reach_no_nonland_card_of_the_library_still_copy(
    tmp_path: Path, frame: dict[str, object]
) -> None:
    log = _write(tmp_path / "opp.jsonl.gz", frame)
    assert transcript_if_untouched(log, 0, RULE) == "same"


@pytest.mark.parametrize(
    "stack",
    [
        "Exile target player's library.",
        "Each opponent exiles the top card of their library.",
        "Its controller may search their library for a card, then shuffle.",
        "Its controller may search their library for a basic land card or a creature card.",
    ],
)
def test_frames_that_can_reach_the_library_still_prevent_copying(
    tmp_path: Path, stack: str
) -> None:
    log = _write(tmp_path / "opp.jsonl.gz", _frame(seat=1, stack=[stack]))
    assert transcript_if_untouched(log, 0, RULE) is None


def test_multiple_shuffles_on_one_turn_require_multiple_land_searches(tmp_path: Path) -> None:
    one_search = _frame("Select a basic land card", turn=4, stack=SEARCH)
    two_shuffles = (_shuffle(1), _shuffle(4), _shuffle(4))
    log = _write(tmp_path / "shuf.jsonl.gz", one_search, events=two_shuffles)
    assert transcript_if_untouched(log, 0, RULE) is None
    # two resolutions: priority passes between them
    two_searches = (one_search, _frame(turn=4), one_search)
    log2 = _write(tmp_path / "shuf2.jsonl.gz", *two_searches, events=two_shuffles)
    assert transcript_if_untouched(log2, 0, RULE) == "same"


def test_ascii_folded_accented_card_names_are_detected_in_logs(tmp_path: Path) -> None:
    rule = SwapRule(("Lim-Dûl's Vault",), (IN,), True)
    assert "lim-dul's vault" in rule.markers
    log = _write(tmp_path / "acc.jsonl.gz", _frame(stack=["Lim-Dul's Vault"]))
    assert transcript_if_untouched(log, 0, rule) is None


def test_plan_comparison_normalizes_dfc_and_short_id_suffixes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = _deck("x/base", "Delver of Secrets // Insectile Aberration")
    variant = _deck("x/var", IN)
    plan = derived_games.derive_deck_plan

    class _Plan:
        def __init__(self, deck: RulesDeckInput, key_cards: list[str]) -> None:
            self.fields = plan(deck).as_dict() | {"key_cards": key_cards}

        def as_dict(self) -> dict[str, object]:
            return self.fields

    keys = {"x/base": ["Delver of Secrets [abc]", "Filler 01"], "x/var": [IN, "Filler 01"]}
    monkeypatch.setattr(derived_games, "derive_deck_plan", lambda d: _Plan(d, keys[d.deck_id]))
    rule = swap_rule(base, variant)
    assert isinstance(rule, SwapRule), rule
    assert rule.removed == ("Delver of Secrets // Insectile Aberration",)
    assert rule.added == (IN,)


def test_missing_repeat_log_reports_missing_log_reason_and_preserves_played_game(
    tmp_path: Path,
) -> None:
    derivation = paired_comparison._Derivation(RULE)
    derivation.checked = 1
    derivation.compare(tmp_path, "expected-sha", "missing-game")
    summary = derivation.summary([])
    assert summary["spot_checks_failed"] == 1
    assert summary["refuted_reason"] == "missing_log"
    note = paired_comparison.derived_games_note(summary)
    assert note is not None and "konnte beim Nachspielen nicht geprüft werden" in note

    evidence = paired_comparison.identity_evidence(
        {"source": "derived", "exposure": None, "failure_class": None},
        seat=0,
        expected_deck_id="x/var",
        expected_seed=1,
    )
    assert evidence["status"] == "UNKNOWN"
    assert "played_game" in evidence["missing"]  # type: ignore[operator]
    assert "exposure" in evidence["missing"]  # type: ignore[operator]


def test_multi_seat_series_and_reuse_baseline_work_with_derivation(tmp_path: Path) -> None:
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"jar")
    decks = {"base": _deck("x/base", OUT), "var": _deck("x/var", IN), "o1": _deck("x/o1", "Z")}
    for name in decks:
        tmp_path.joinpath(f"{name}.json").write_text(name, encoding="utf-8")
    pool = _Pool(games_folder(tmp_path), lambda _seed: False)
    plan = {"seeds": list(range(1, 7)), "tested_seats": [0, 1], "budget_pairs": 12}
    player = paired_comparison.parallel_window_player(
        tmp_path,
        series_id="ms",
        base_deck=decks["base"],
        variant_deck=decks["var"],
        opponents=[decks["o1"]],
        paths_by_deck_id={f"x/{name}": tmp_path / f"{name}.json" for name in decks},
        look_every_pairs=12,
        workers=2,
        games_per_jvm=4,
        pool=pool,  # type: ignore[arg-type]
        command=("java", "-jar", str(jar), "full-game"),
        reuse_baseline=True,
        **plan,  # type: ignore[arg-type]
    )
    result = paired_comparison.run_comparison_series(
        base_deck_id="x/base",
        variant_deck_id="x/var",
        opponent_ids=["x/o1"],
        series_id="ms",
        look_every_pairs=12,
        play=player,
        **plan,  # type: ignore[arg-type]
    )
    assert result["derived_games"] is not None
    assert result["derived_games"]["total_variant_games"] == 12
    assert result["derived_games"]["spot_checks_verified"] >= 1  # type: ignore[operator]


# --- independent review of #2550 ----------------------------------------------------------


def _land(prompt: str, **changes: object) -> dict[str, object]:
    return _frame(prompt, turn=4, **({"stack": SEARCH} | changes))


@pytest.mark.parametrize(
    ("shuffles", "frames"),
    [
        # a land put from hand is no search: Chulane, its yes/no question and its follow-up
        (1, [_land("Put a land card from your hand onto the battlefield?", decision_class="choose_use")]),
        (1, [_land("Select a land card", decision_class="choose_object")]),
        (1, [_land("Select a land card from your graveyard")]),
        # a land picked from revealed cards, under an object that searches nothing
        (1, [_land("Select a land card", stack=["Growth Spiral"])]),
        # the yes/no question of a search is not a second search
        (
            2,
            [
                _land("Search your library for a basic land card?", decision_class="choose_use"),
                _land("Select a basic land card"),
            ],
        ),
        # one search that picks two lands shuffles once
        (
            2,
            [
                _land("Select basic land card (selected 0 of 2)"),
                _land("Select basic land card (selected 1 of 2)"),
            ],
        ),
    ],
)  # fmt: skip
def test_an_unexplained_shuffle_is_not_masked_by_land_prompts(
    tmp_path: Path, shuffles: int, frames: list[dict[str, object]]
) -> None:
    """One shuffle more on the turn than searches the log shows: the game is played."""
    events = (_shuffle(1), *[_shuffle(4)] * shuffles)
    log = _write(tmp_path / "g.jsonl.gz", *frames, events=events)
    assert transcript_if_untouched(log, 0, RULE) is None


@pytest.mark.parametrize(
    "frames",
    [
        [_land("Select a basic land card")],
        [_land("Select a Forest card", stack=["Nature's Lore"])],
        [_land("Select a land card", stack=["Crop Rotation", "Chulane, Teller of Tales"])],
        [
            _land("Select basic land card (selected 0 of 2)"),
            _land("Select basic land card (selected 1 of 2)"),
        ],
    ],
)
def test_a_logged_library_search_explains_its_own_shuffle(
    tmp_path: Path, frames: list[dict[str, object]]
) -> None:
    log = _write(tmp_path / "g.jsonl.gz", *frames, events=(_shuffle(1), _shuffle(4)))
    assert transcript_if_untouched(log, 0, RULE) == "same"


@pytest.mark.parametrize(
    "frame",
    [
        _frame("Select a card", seat=1, stack=["Cruel Fate"], decision_class="choose_object"),
        _frame("Select a creature card", seat=1, stack=["Some Spell"], private_selection=True),
        _frame("Select a card to exile", seat=1, decision_class="choose_object", chosen=[]),
        _frame("Select a card (discard cost) or a revealed card", seat=1, private_selection=True),
        _frame("Put it onto the battlefield? (revealed card)", seat=1, decision_class="choose_use"),
    ],
)
def test_an_opponents_unknown_card_choice_is_never_copied(
    tmp_path: Path, frame: dict[str, object]
) -> None:
    log = _write(tmp_path / "opp.jsonl.gz", frame)
    assert transcript_if_untouched(log, 0, RULE) is None


@pytest.mark.parametrize(("owner", "expected"), [(0, None), (1, "same")])
def test_an_own_card_face_down_in_exile_is_never_copied(
    tmp_path: Path, owner: int, expected: str | None
) -> None:
    """An opponent's effect exiled our top card face down without any choice in the log."""
    players = [{"seat": owner, "exile": ["(verdeckt)"]}]
    log = _write(tmp_path / "g.jsonl.gz", _frame(seat=1, players=players))
    assert transcript_if_untouched(log, 0, RULE) == expected


def test_an_opponents_pick_from_a_public_zone_or_as_a_discard_cost_copies(tmp_path: Path) -> None:
    """The engine places the first pick in a public zone; the second pays from the payer's hand."""
    log = _write(
        tmp_path / "opp.jsonl.gz",
        _frame(
            "Select a creature card", seat=1, chosen=["Sun Titan"], stack=["Quintorius, Loremaster"]
        ),
        _frame("Select a card (discard cost)", seat=1, private_selection=True),
    )
    assert transcript_if_untouched(log, 0, RULE) == "same"


@pytest.mark.parametrize(
    "prompt",
    [
        "Select a card to discard",
        "Select a card from your graveyard",
        "Select a basic land card",
        "Select a card (1 more) to put on the bottom of your library",
    ],
)
def test_an_opponents_known_safe_card_choice_still_copies(tmp_path: Path, prompt: str) -> None:
    log = _write(tmp_path / "opp.jsonl.gz", _frame(prompt, seat=1, private_selection=True))
    assert transcript_if_untouched(log, 0, RULE) == "same"
    # with a swapped land the lands-only choice is no longer safe
    if "land" in prompt:
        assert transcript_if_untouched(log, 0, SwapRule((OUT,), ("Forest",), False)) is None


@pytest.mark.parametrize("moment", ["compared", "repeat_played"])
def test_a_cancel_around_the_refutation_keeps_no_copied_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, moment: str
) -> None:
    """Seed 13's repeat differs in window 2, after window 1 already counted copies; the user
    cancels before the window's games are through."""
    cancel = {"now": False}
    original_compare = paired_comparison._Derivation.compare
    original_play = _Pool._play

    def compare(self, games_dir, expected, game_id):  # type: ignore[no-untyped-def]
        original_compare(self, games_dir, expected, game_id)
        cancel["now"] = cancel["now"] or (moment == "compared" and self.refuted_by is not None)

    def play(self, task, record):  # type: ignore[no-untyped-def]
        summary = original_play(self, task, record)
        cancel["now"] = cancel["now"] or (
            moment == "repeat_played" and task.task_id == "variant:13:0"
        )
        return summary

    monkeypatch.setattr(paired_comparison._Derivation, "compare", compare)
    monkeypatch.setattr(_Pool, "_play", play)
    looks: list[paired_comparison.LookSnapshot] = []
    with pytest.raises(RuntimeError, match="abgebrochen"):
        _series(
            tmp_path,
            odd=lambda seed: seed in {13, 2, 3},
            looks=looks,
            is_cancelled=lambda: cancel["now"],
        )
    assert cancel["now"]
    assert [p["seed"] for look in looks for p in look["pairs"] if p.get("variant_source")] == []


def test_every_look_says_how_many_of_its_pairs_are_copies(tmp_path: Path) -> None:
    looks: list[paired_comparison.LookSnapshot] = []
    result, _, _ = _series(tmp_path, looks=looks)
    assert looks
    for look in looks:
        copied = sum(p.get("variant_source") == "derived" for p in look["pairs"])
        summary = look["derived_games"]
        assert summary is not None and summary["derived_count"] == copied > 0
        assert any(f"{copied} von" in text and "abgeleitet" in text for text in look["warnings"])
        view = paired_series.look_interim_view(look, budget_pairs=24, observed_at="t")
        assert view["derived_games"] == summary
        assert "abgeleitet" in str(view["derived_games_note"])
    assert result["derived_games"] is not None


def test_stored_and_live_pair_rows_keep_the_copy_mark() -> None:
    pair = {"seed": 1, "seat": 0, "base_game_id": "b", "variant_game_id": "v", "difference": 0.0}
    pairs = [pair | {"variant_source": "derived"}, pair]
    job = object.__new__(paired_series.PairedSeriesJob)
    job.result = {"pairs": pairs}
    _, live = job._build_live_paired_views()
    stored = paired_series.PairedSeriesManager._normalize_disk_series(
        {"status": "completed", "result": {"pairs": pairs}}
    )["seed_pairs"]
    for rows in (live, stored):
        assert [row.get("variant_source") for row in rows] == ["derived", None]  # type: ignore[union-attr]


@pytest.mark.parametrize(("odd_seed", "copies"), [(None, 19), (13, 0)])
def test_the_player_counts_the_copies_it_gave_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, odd_seed: int | None, copies: int
) -> None:
    """The remaining time must not expect a copy to be played; refuted copies are played."""
    players: list[paired_comparison.WindowPlayer] = []
    original = paired_comparison.parallel_window_player

    def keep(*args, **kwargs):  # type: ignore[no-untyped-def]
        players.append(original(*args, **kwargs))
        return players[-1]

    monkeypatch.setattr(paired_comparison, "parallel_window_player", keep)
    _series(tmp_path, odd=lambda seed: seed == odd_seed)
    assert players[0].games_derived() == copies


@pytest.mark.parametrize(
    "text",
    [
        "ability (Cascade)",
        "ability (Discover 4)",
        "ability (Exile cards from the top of your library until you exile a nonland card.)",
        "ability (Reveal cards from the top of your library until you reveal a creature card.)",
    ],
)
def test_a_game_that_dug_through_the_library_is_never_copied(tmp_path: Path, text: str) -> None:
    log = _write(tmp_path / "g.jsonl.gz", _frame(stack=[text]))
    assert transcript_if_untouched(log, 0, RULE) is None


@pytest.mark.parametrize(
    "entry",
    [
        "Daring Discovery",
        "Open the Way",
        "Hurl into History",
        "Kaboom!",
        "Treasure Hunt",
        "Demonic Consultation",
        "ability (Reveal cards until two nonland cards are revealed.)",
    ],
)
def test_a_digging_spell_named_on_the_stack_is_never_copied(tmp_path: Path, entry: str) -> None:
    log = _write(tmp_path / "g.jsonl.gz", _frame(stack=[entry]))
    assert transcript_if_untouched(log, 0, RULE) is None


def test_a_card_name_with_cascade_on_the_battlefield_does_not_refuse(tmp_path: Path) -> None:
    board = [{"seat": 0, "battlefield": ["Cascade Bluffs", "Dreamroot Cascade"]}]
    log = _write(tmp_path / "g.jsonl.gz", _frame(players=board))
    assert transcript_if_untouched(log, 0, RULE) == "same"


def test_a_source_is_judged_by_its_rules_text_not_by_its_name(tmp_path: Path) -> None:
    log = _write(tmp_path / "g.jsonl.gz", _frame(source="Cascade Bluffs"))
    assert transcript_if_untouched(log, 0, RULE) == "same"
    log = _write(tmp_path / "h.jsonl.gz", _frame(source="Bloodbraid Elf"))
    assert transcript_if_untouched(log, 0, RULE) is None
