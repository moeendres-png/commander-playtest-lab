"""What does the pilot tap for "Tap two untapped artifacts you control: Draw a card"? (#2205)

Plays a legal singleton two-seat test pod on the real XMage engine and records, for every nested
Shimmer Dragon cost, the objects the engine offered and the ones the unchanged controller path
returned. Nothing is injected: the engine offers, the pilot picks. A pick is comparable when the
offer held at least two untapped noncreature tokens without a mana ability and also a mana source.

    python scripts/analysis/tap_cost_offer_probe_2205.py --jar BRIDGE.jar --seeds 1-30 --out new.json
    # the same games with another pilot: PYTHONPATH=<other checkout>/src python ... --out old.json

LOCAL_OBSERVED measurement of one cost choice; no win rate, no deck strength, no qualification.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import benchmark_xmage_full_games as bench  # noqa: E402
import run_real_4p_full_game_smoke as smoke  # noqa: E402

from commander_lab.agents.card_knowledge import card_facts  # noqa: E402
from commander_lab.candidates.models import FutureXmageScenario  # noqa: E402
from commander_lab.engine.rules.fast_jvm_options import fast_jvm_options  # noqa: E402
from commander_lab.engine.rules.frame_digest import (  # noqa: E402
    FrameDigestRunner,
    _ObservingPolicy,
)
from commander_lab.engine.rules.full_game_pilot.common import offers_mana_ability  # noqa: E402
from commander_lab.engine.rules.full_game_pilot_views import (  # noqa: E402
    is_creature_entry,
    is_land_entry,
)
from commander_lab.models import RulesDeckInput  # noqa: E402

SOURCE = "Shimmer Dragon"
SPELLS = [
    "Shimmer Dragon",
    "Academy Manufactor",
    "Tireless Tracker",
    "Tireless Provisioner",
    "Llanowar Elves",
    "Elvish Mystic",
    "Fyndhorn Elves",
    "Sol Ring",
    "Arcane Signet",
    "Jaspera Sentinel",
    "Coiling Oracle",
    "Wall of Blossoms",
    "Elvish Visionary",
    "Risen Reef",
    "Eternal Witness",
    "Solemn Simulacrum",
    "Cloudkin Seer",
    "Wood Elves",
    "Farhaven Elf",
    "Kodama's Reach",
    "Cultivate",
    "Rampant Growth",
    "Nature's Lore",
    "Three Visits",
    "Llanowar Visionary",
    "Birds of Paradise",
    "Fierce Empath",
    "Worldly Tutor",
    "Sylvan Tutor",
    "Chord of Calling",
    "Finale of Devastation",
    "Shared Summons",
    "Eldritch Evolution",
    "Summoner's Pact",
    "Fauna Shaman",
    "Survival of the Fittest",
    "Brainstorm",
    "Ponder",
    "Preordain",
    "Harmonize",
    "Rishkar's Expertise",
    "Divination",
]


def _deck(name: str, commander: str, mainboard: list[str]) -> RulesDeckInput:
    deck = RulesDeckInput(
        deck_id=name, name=name, commander_names=(commander,), mainboard=tuple(mainboard)
    )
    return smoke._ensure_deck_hash(deck)[0]


def _pod() -> tuple[RulesDeckInput, RulesDeckInput]:
    lands = 99 - len(SPELLS)
    basics = ["Island"] * (lands // 2) + ["Forest"] * (lands - lands // 2)
    return (
        _deck("probe-lonis", "Lonis, Cryptozoologist", [*basics, *SPELLS]),
        _deck("probe-idle", "Isamaru, Hound of Konda", ["Plains"] * 99),
    )


class _Policy(_ObservingPolicy):
    costs: list[tuple[dict[str, Any], dict[str, Any]]]

    def decide(self, request: dict[str, Any]) -> dict[str, Any]:
        source = request.get("source_object") or {}
        asked = (
            copy.deepcopy(request)
            if request.get("decision_class") == "choose_object"
            and source.get("source_name") == SOURCE
            else None
        )
        answer = super().decide(request)
        if asked is not None:
            self.costs.append((asked, copy.deepcopy(answer)))
        return answer


class _Runner(FrameDigestRunner):
    def __init__(self, *args: Any, **options: Any) -> None:
        super().__init__(*args, **options)
        self.costs: list[tuple[dict[str, Any], dict[str, Any]]] = []

    def _validated_policy(self, scenario: Any, decks: Any, pilots: Any) -> Any:
        base = super()._validated_policy(scenario, decks, pilots)
        policy = _Policy(base, base._frame_digest)
        policy.costs = self.costs
        return policy


def _is_mana(item: dict[str, Any]) -> bool:
    return bool(item["producible_mana_colors"]) or any(map(offers_mana_ability, item["abilities"]))


def _mana(item: dict[str, Any]) -> int:
    """Mana one untapped permanent can add: a land or source 1, Sol Ring 2, a sick creature 0."""
    if is_creature_entry(item) and item["summoning_sick"]:
        return 0
    return 2 if item["name"] == "Sol Ring" else int(is_land_entry(item) or _is_mana(item))


def cost_row(request: dict[str, Any], answer: dict[str, Any]) -> dict[str, Any]:
    """One cost: what was offered, what was tapped, and whether two idle tokens were there."""
    state = request["pilot_state"]
    actor = next(p for p in state["players"] if p["player_id"] == state["actor_id"])
    board = {item["object_id"]: item for item in actor["battlefield"]}
    ids = [option["metadata"]["object_id"] for option in request["legal_options"]]
    offered = [board[object_id] for object_id in ids if object_id in board]
    picked = [board[object_id] for object_id in answer["selected_option_ids"]]
    idle = [
        i
        for i in offered
        if i["is_token"] and i["toughness"] == 0 and not i["tapped"] and not _is_mana(i)
    ]
    lost = sum(_mana(item) for item in picked)
    before = sum(_mana(item) for item in board.values() if not item["tapped"])
    hand = [card_facts(card["name"]) for card in actor["hand"]]
    return {
        "decision_offset": request["decision_offset"],
        "turn": state["turn_number"],
        "phase": state["phase"],
        "offered": sorted(item["name"] for item in offered),
        "tapped": sorted(item["name"] for item in picked),
        # name and offer position in the order they were sent: shows a pick that differs only there
        "tapped_order": [
            f"{board[i]['name']}@{ids.index(i)}" for i in answer["selected_option_ids"]
        ],
        "offered_unknown": len(ids) - len(offered),
        "offered_already_tapped": sum(item["tapped"] for item in offered),
        "comparable": len(idle) >= 2 and any(map(_is_mana, offered)),
        "mana_source_tapped": any(map(_is_mana, picked)),
        "own_main_phase": state["active_player_id"] == state["actor_id"]
        and "main" in state["phase"],
        # by mana value only: colours are not checked, so this is an upper bound
        "hand_card_priced_out": any(
            before - lost < card.mana_value <= before for card in hand if card and not card.is_land
        ),
    }


def play(jar: Path, seed: int) -> dict[str, Any]:
    own, idle = _pod()
    scenario = FutureXmageScenario(
        candidate_id=own.deck_id,
        deck_hash=str(own.deck_hash),
        opponent_deck_ids=(idle.deck_id,),
        player_count=2,
        seat=1,
        scenario_id="tap-cost-offer-probe-2205",
        seed=seed,
        xmage_commit=smoke.XMAGE_COMMIT,
        bridge_version="xmage-engine-bridge-0.1.0-SNAPSHOT",
        pilot_identity="GenericCommanderPilot",
        pilot_version="1.0.0",
        decision_policy_version="xmage-full-game-policy-1.0.0",
    )
    command = bench.bridge_command(jar, [*fast_jvm_options(jar), "-Xmx2g"])
    runner = _Runner(command, private_card_repository=True)
    row: dict[str, Any] = {"seed": seed}
    try:
        result = runner.run(
            scenario=scenario,
            decks=(own, idle),
            pilots=(smoke._binding(1, own), smoke._binding(2, idle)),
        )
        row |= {
            "status": "ok",
            "semantic": result.semantic_transcript_sha256,
            "decisions": result.decision_count,
        }
    except Exception as exc:  # a failed game is a result row, not a crash
        row |= {"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:400]}
    row["costs"] = [cost_row(*cost) for cost in runner.costs]
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seeds", type=bench._seeds, required=True)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    with ThreadPoolExecutor(args.workers) as pool:
        games = list(pool.map(lambda seed: play(args.jar, seed), args.seeds))
    costs = [cost for game in games for cost in game["costs"]]
    comparable = [cost for cost in costs if cost["comparable"]]
    summary = {
        "games": len(games),
        "games_finished": sum(game["status"] == "ok" for game in games),
        "games_with_cost": sum(bool(game["costs"]) for game in games),
        "costs": len(costs),
        "costs_offering_tapped_or_unknown": sum(
            bool(c["offered_already_tapped"] or c["offered_unknown"]) for c in costs
        ),
        "comparable": len(comparable),
        "comparable_mana_source_tapped": sum(c["mana_source_tapped"] for c in comparable),
        "of_these_in_own_main_phase": sum(
            c["mana_source_tapped"] and c["own_main_phase"] for c in comparable
        ),
        "of_these_with_a_hand_card_priced_out": sum(
            c["mana_source_tapped"] and c["own_main_phase"] and c["hand_card_priced_out"]
            for c in comparable
        ),
    }
    report = {
        "evidence_class": "LOCAL_OBSERVED",
        "xmage_commit": smoke.XMAGE_COMMIT,
        "bridge_jar_sha256": bench.file_sha256(args.jar),
        "summary": summary,
        "games": games,
    }
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return 0 if summary["games"] == summary["games_finished"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
