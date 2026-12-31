"""Real pilot requests: the pilot answers the shapes the bridge really sends (#787, #862).

``tests/fixtures/pilot_real_requests/real_pod_v1.jsonl.gz`` is a stratified sample of the
requests that real XMage games of the real pod put to the policy
(``scripts/pilot_request_corpus.py record``). No JVM runs here: every request is answered by
a fresh policy and checked for a legal answer. A pilot that reads a renamed or moved field,
or a request shape that no hand-built fixture imagines, fails here.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "pilot_request_corpus.py"
spec = importlib.util.spec_from_file_location("pilot_request_corpus_under_test", SCRIPT)
assert spec and spec.loader
corpus_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(corpus_tool)

from commander_lab.engine.rules.full_game_pilot import ExternalPilotDecisionPolicy  # noqa: E402


def _record(decision_class: str, index: int, options: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "seed": 1,
        "request": {
            "decision_class": decision_class,
            "decision_id": f"d{index}",
            "legal_options": options,
        },
        "answer": {},
    }


PASS = {"option_id": "p", "option_type": "pass_priority", "metadata": {}}
SPELL = {
    "option_id": "s",
    "option_type": "activated_ability",
    "metadata": {"ability_type": "spell"},
}
MANA = {"option_id": "m", "option_type": "mana_ability", "metadata": {"ability_type": "mana"}}


def test_bucket_tells_the_windows_of_a_priority_decision_apart() -> None:
    bucket = corpus_tool._bucket
    assert bucket({"decision_class": "priority", "legal_options": [PASS]}) == "pass_only"
    assert bucket({"decision_class": "priority", "legal_options": [PASS, MANA]}) == "mana"
    assert bucket({"decision_class": "priority", "legal_options": [PASS, MANA, SPELL]}) == (
        "mana+spell"
    )
    assert bucket({"decision_class": "target", "legal_options": [PASS]}) == "one"
    assert bucket({"decision_class": "target", "legal_options": [PASS] * 9}) == "many"


def test_selection_keeps_the_rare_window_before_the_common_one_fills_the_quota() -> None:
    records = [_record("priority", i, [PASS]) for i in range(200)]
    records += [_record("priority", 1000 + i, [PASS, MANA, SPELL]) for i in range(5)]
    chosen = corpus_tool.select_corpus(records, caps={"priority": 20})
    assert len(chosen) == 20
    spell_windows = [r for r in chosen if len(r["request"]["legal_options"]) == 3]
    assert len(spell_windows) == 5, "every castable-spell window is kept"


def test_selection_is_deterministic_and_keeps_a_small_class_whole() -> None:
    records = [_record("priority", i, [PASS]) for i in range(100)]
    records += [_record("pile", 500 + i, [PASS, MANA]) for i in range(3)]
    first = corpus_tool.select_corpus(records, caps={"priority": 10})
    second = corpus_tool.select_corpus(copy.deepcopy(records), caps={"priority": 10})
    assert first == second
    assert sum(1 for r in first if r["request"]["decision_class"] == "pile") == 3
    assert sum(1 for r in first if r["request"]["decision_class"] == "priority") == 10


@pytest.mark.parametrize(
    ("answer", "needle"),
    [
        ({"selected_option_ids": ["nope"]}, "were not offered"),
        ({"selected_option_ids": ["a", "a"]}, "twice"),
        ({"selected_option_ids": []}, "minimum"),
        ({"selected_option_ids": ["a", "b"]}, "maximum"),
        ({"selected_option_ids": ["a"], "decision_id": "other"}, "decision id"),
        ({"selected_option_ids": ["a"], "actor_id": "other"}, "actor id"),
    ],
)
def test_legality_check_flags_each_defect(answer: dict[str, Any], needle: str) -> None:
    request = {
        "decision_id": "d",
        "actor_id": "x",
        "minimum_selections": 1,
        "maximum_selections": 1,
        "legal_options": [{"option_id": "a"}, {"option_id": "b"}],
    }
    full = {"decision_id": "d", "actor_id": "x", **answer}
    problems = corpus_tool.legality_problems(request, full)
    assert any(needle in p for p in problems), problems
    ok = {"decision_id": "d", "actor_id": "x", "selected_option_ids": ["a"]}
    assert corpus_tool.legality_problems(request, ok) == []


CORPUS = corpus_tool.DEFAULT_CORPUS


@pytest.fixture(scope="module")
def corpus() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return corpus_tool.load_corpus(CORPUS)


@pytest.fixture(scope="module")
def replayed(corpus: tuple[dict[str, Any], list[dict[str, Any]]]) -> list[dict[str, Any]]:
    return corpus_tool.replay(corpus[1])


def test_corpus_is_large_and_covers_the_decision_classes_of_a_real_game(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]],
) -> None:
    header, rows = corpus
    classes = {row["class"] for row in rows}
    assert len(rows) >= 300
    assert classes <= ExternalPilotDecisionPolicy._SUPPORTED_CLASSES
    # The classes a real pod meets in every game; a corpus without one has lost its sample.
    assert {"priority", "mana_payment", "target", "declare_attacker", "choose_use"} <= classes
    assert len(classes) >= 14
    assert header["stateless"] >= len(rows) * 0.8


def test_every_real_request_is_answered_without_raising_and_legally(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]], replayed: list[dict[str, Any]]
) -> None:
    _, rows = corpus
    failures = []
    for row, outcome in zip(rows, replayed, strict=True):
        if outcome["answer"] is None:
            failures.append((row["class"], outcome["error"]))
            continue
        problems = corpus_tool.legality_problems(row["request"], outcome["answer"])
        if problems:
            failures.append((row["class"], problems))
    assert failures == []


def test_replay_is_deterministic(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]], replayed: list[dict[str, Any]]
) -> None:
    _, rows = corpus
    again = corpus_tool.replay(rows)
    assert [corpus_tool.answer_key(o["answer"] or {}) for o in again] == [
        corpus_tool.answer_key(o["answer"] or {}) for o in replayed
    ]


def _first(rows: list[dict[str, Any]], decision_class: str) -> dict[str, Any]:
    return next(r for r in rows if r["class"] == decision_class and r["stateless"])


def test_a_renamed_option_id_is_caught(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]],
) -> None:
    """Negative control: the check fails when the bridge renames the field the pilot answers by."""
    row = copy.deepcopy(_first(corpus[1], "priority"))
    for option in row["request"]["legal_options"]:
        option["id"] = option.pop("option_id")
    outcome = corpus_tool.replay([row])[0]
    caught = outcome["answer"] is None or bool(
        corpus_tool.legality_problems(row["request"], outcome["answer"])
    )
    assert caught is True


def test_a_moved_players_list_changes_the_answer_or_raises(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]],
) -> None:
    """Negative control: a state shape the pilot cannot read must not pass as the same answer."""
    rows = [r for r in corpus[1] if r["class"] == "declare_attacker" and r["stateless"]]
    assert rows, "the corpus has a stateless attack declaration"
    differing = 0
    for row in rows:
        mutated = copy.deepcopy(row)
        state = mutated["request"]["pilot_state"]
        state["seats"] = state.pop("players")
        outcome = corpus_tool.replay([mutated])[0]
        if outcome["answer"] is None or corpus_tool.answer_key(outcome["answer"]) != (
            corpus_tool.answer_key(row["answer"])
        ):
            differing += 1
    assert differing > 0


def _break_priority_answers(monkeypatch: pytest.MonkeyPatch, *, legal: bool) -> None:
    """Make the policy answer every priority window wrongly (``legal``: with another real option)."""
    original = ExternalPilotDecisionPolicy.decide

    def decide(self: ExternalPilotDecisionPolicy, request: dict[str, Any]) -> dict[str, Any]:
        answer = original(self, request)
        if request.get("decision_class") == "priority":
            options = [o["option_id"] for o in request["legal_options"]]
            answer = {
                **answer,
                "selected_option_ids": [options[-1] if legal else "not-offered"],
            }
        return answer

    monkeypatch.setattr(ExternalPilotDecisionPolicy, "decide", decide)


def test_a_pilot_that_answers_with_an_unoffered_option_is_caught(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control for the legality check on real request shapes."""
    _, rows = corpus
    _break_priority_answers(monkeypatch, legal=False)
    problems = [
        corpus_tool.legality_problems(row["request"], outcome["answer"])
        for row, outcome in zip(rows, corpus_tool.replay(rows), strict=True)
        if row["class"] == "priority"
    ]
    assert problems and all(problems)


def test_diff_reports_paid_cast_fixes_and_counts_an_additionally_changed_pilot(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    corpus: tuple[dict[str, Any], list[dict[str, Any]]],
    replayed: list[dict[str, Any]],
) -> None:
    args = type("Args", (), {"corpus": CORPUS})()
    assert corpus_tool.diff(args) == 0
    quiet = capsys.readouterr().out
    # Preserve the historical engine recording: the deliberately changed answers are the two
    # declined unfunded Chandra casts, the two round-5 ramp casts the pilot now takes first
    # (the ramp bonus counts game rounds, not the engine's per-player turn counter), the
    # one block the #2052 urgent rule no longer spends on a chump a cheaper creature can
    # take, and the one forced graveyard exile #2053 now answers with the cheaper card,
    # the two answers that rest on a card XMage spells without its accents (#2487), and the
    # Relic of Sauron the pilot no longer taps for cards in its own upkeep (#2487), and the
    # first-strike block that now counts as a free kill (review finding R6-02), and the Lotus
    # Field two-land sacrifice that now ranks the basic Plains ahead of Sacred Peaks (M6 Phase 1).
    # Every other stateless answer must stay identical.
    changed_rows = [
        (row, outcome)
        for row, outcome in zip(corpus[1], replayed, strict=True)
        if row["stateless"]
        and corpus_tool.answer_key(outcome["answer"]) != corpus_tool.answer_key(row["answer"])
    ]
    assert len(changed_rows) == 11

    def chosen(row: dict[str, Any], answer: dict[str, Any]) -> dict[str, Any]:
        options = row["request"]["legal_options"]
        return next(o for o in options if o["option_id"] in answer["selected_option_ids"])

    paid_cast_rows = [(r, o) for r, o in changed_rows if r["class"] == "choose_use"]
    assert {row["request"]["prompt"] for row, _ in paid_cast_rows} == {
        "Cast Talisman of Creativity? (You still pay the costs)",
        "Cast Fellwar Stone? (You still pay the costs)",
    }
    for row, outcome in paid_cast_rows:
        assert chosen(row, row["answer"])["metadata"]["value"] is True
        assert chosen(row, outcome["answer"])["metadata"]["value"] is False

    ramp_rows = [(r, o) for r, o in changed_rows if r["class"] == "priority"]
    assert sorted(
        (chosen(row, row["answer"])["label"], chosen(row, outcome["answer"])["label"])
        for row, outcome in ramp_rows
    ) == [
        (
            "Naktamun Lorespinner \u2014 Cast Naktamun Lorespinner",
            "Seize the Spoils \u2014 Cast Seize the Spoils",
        ),
        (
            # Only the seat's own trigger was on the stack: the mana waits for the main phase.
            "Relic of Sauron \u2014 {3}, {T}: Draw two cards, then discard a card.",
            "Pass priority",
        ),
        ("Swamp \u2014 Play Swamp", "Relic of Sauron \u2014 Cast Relic of Sauron"),
    ]

    block_rows = [(r, o) for r, o in changed_rows if r["class"] == "declare_blocker"]
    assert len(block_rows) == 2
    # R6-02: Lorehold Archivist (3/2, first strike) kills the 2/2 Guttersnipe before it deals
    # damage (CR 510.4); the recorded pilot read a trade and let it through.
    free_kills = [(r, o) for r, o in block_rows if not r["answer"]["selected_option_ids"]]
    assert [chosen(r, o["answer"])["label"] for r, o in free_kills] == [
        "Lorehold Archivist blocks Guttersnipe"
    ]
    for row, outcome in (pair for pair in block_rows if pair not in free_kills):
        # #2052: at 8 life against 18 damage the Claim Jumper no longer chumps the 6/6
        # Orc Army Token - an untapped Spirit Token worth less takes that hit when it is
        # asked - so the Jumper takes the block that kills, Notion Thief.
        assert "Orc Army Token" in chosen(row, row["answer"])["label"]
        assert "Notion Thief" in chosen(row, outcome["answer"])["label"]

    target_rows = [(r, o) for r, o in changed_rows if r["class"] == "target"]
    assert len(target_rows) == 1
    for row, outcome in target_rows:
        # #2053: Augusta, Order Returned makes each player exile a card from their own
        # graveyard. The recorded pilot gave up Boros Charm (mana value 2); a card the
        # actor is forced to lose is worth what it could still become, so the pilot now
        # gives up the cheaper Swords to Plowshares (mana value 1).
        assert "Boros Charm" in chosen(row, row["answer"])["label"]
        assert "Swords to Plowshares" in chosen(row, outcome["answer"])["label"]

    accent_rows = [(r, o) for r, o in changed_rows if "Troll of Khazad-dum" in str(r["request"])]
    # #2487: with its facts known, the 6/5 Troll of Khazad-d\u00fbm comes back over Hostage Taker.
    assert (
        "Hostage Taker",
        "Troll of Khazad-dum",
    ) in {
        (chosen(row, row["answer"])["label"], chosen(row, outcome["answer"])["label"])
        for row, outcome in accent_rows
        if row["class"] == "choose_object"
    }
    land_sac_rows = [
        (r, o)
        for r, o in changed_rows
        if r["class"] == "choose_object" and "(to sacrifice)" in str(r["request"].get("prompt", ""))
    ]
    assert len(land_sac_rows) == 1
    sac_row, sac_outcome = land_sac_rows[0]
    sac_labels = {o["option_id"]: o["label"] for o in sac_row["request"]["legal_options"]}
    assert [sac_labels[oid] for oid in sac_row["answer"]["selected_option_ids"]] == [
        "Sacred Peaks",
        "Plains",
    ]
    assert [sac_labels[oid] for oid in sac_outcome["answer"]["selected_option_ids"]] == [
        "Plains",
        "Sacred Peaks",
    ]
    assert "changed in total: 11 of" in quiet, quiet

    _break_priority_answers(monkeypatch, legal=True)
    assert corpus_tool.diff(args) == 0
    loud = capsys.readouterr().out
    priority_line = next(line for line in loud.splitlines() if line.strip().startswith("priority"))
    changed = int(priority_line.split()[1])
    assert changed > 0, loud
    assert "changed in total: 11 of" not in loud


def test_a_full_dump_is_replayed_with_one_policy_per_seed(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full dump is a game: the policy remembers what the seat was asked earlier."""
    rows = sorted((r for r in corpus[1] if r["stateless"]), key=lambda r: int(r["seed"]))[:80]
    made: list[int] = []
    original = corpus_tool.fresh_policy
    monkeypatch.setattr(
        corpus_tool, "fresh_policy", lambda seed: made.append(seed) or original(seed)
    )
    outcomes = corpus_tool.replay_game(rows)
    assert len(outcomes) == len(rows) and all(o["answer"] is not None for o in outcomes)
    assert made == sorted({int(r["seed"]) for r in rows})
    assert len(made) < len(rows)


def test_engine_keys_are_redacted_so_the_secret_scan_has_nothing_to_flag() -> None:
    """The engine's ``xmage_key`` (two UUIDs) reads as a generic API key to the broad secret scan."""
    request = {
        "decision_class": "priority",
        "legal_options": [
            {"option_id": "o1", "metadata": {"xmage_key": "89f4d02a_2f7da8a4", "name": "Rage"}},
            {"option_id": "o2", "metadata": {"nested": [{"xmage_key": "x"}]}},
        ],
    }
    redacted = corpus_tool.redact_engine_keys(request)
    first, second = redacted["legal_options"]
    assert first["metadata"] == {"xmage_key": corpus_tool.REDACTED_ENGINE_KEY, "name": "Rage"}
    assert second["metadata"]["nested"][0]["xmage_key"] == corpus_tool.REDACTED_ENGINE_KEY
    # Control: the input is copied, not changed, and other fields keep their values.
    assert request["legal_options"][0]["metadata"]["xmage_key"] == "89f4d02a_2f7da8a4"
    assert first["option_id"] == "o1"


def test_the_committed_corpus_carries_no_raw_engine_keys(
    corpus: tuple[dict[str, Any], list[dict[str, Any]]],
) -> None:
    values = {
        match
        for row in corpus[1]
        for match in re.findall(r'"xmage_key":"([^"]*)"', json.dumps(row, separators=(",", ":")))
    }
    assert values <= {corpus_tool.REDACTED_ENGINE_KEY}
