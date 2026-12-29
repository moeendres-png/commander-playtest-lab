from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from commander_lab.engine.structural.profiles import build_default_profile
from commander_lab.models import CardIdentity, CardRole, StructuralCardProfile


def test_profile_snapshot_is_valid_and_complete(repo_root, structural_profiles) -> None:
    raw = json.loads(
        (repo_root / "data/cards/structural_role_profiles.json").read_text(encoding="utf-8")
    )
    assert raw["estimate_type"] == "structural_model_estimates"
    assert raw["profile_count"] == 195
    assert len(structural_profiles.profiles) == 195
    assert all(profile.roles for profile in structural_profiles.profiles)


def test_current_decks_have_complete_role_coverage(structural_decks) -> None:
    deck = structural_decks["rogshai/current"]
    assert len(deck.cards) == 100
    assert all(card.roles for card in deck.cards)
    assert sum(card.is_land for card in deck.cards) == 36


def test_multiple_roles_and_structural_dimensions_are_present(structural_profiles) -> None:
    korvold = structural_profiles.resolve("Korvold, Fae-Cursed King")
    assert {CardRole.DRAW, CardRole.ENGINE, CardRole.PAYOFF}.issubset(korvold.roles)
    assert korvold.commander_synergy > 0
    assert 0 <= korvold.turn_cycle_risk <= 1
    assert korvold.multiplayer_scaling >= 0


@pytest.mark.parametrize(
    ("name", "oracle_text", "is_counter"),
    [
        ("Silence", "Your opponents can't cast spells this turn.", False),
        ("Negate", "Counter target noncreature spell.", True),
        ("Counterspell", "Counter target spell.", True),
    ],
)
def test_only_cards_that_counter_carry_the_counter_role(
    name: str, oracle_text: str, is_counter: bool
) -> None:
    """Silence stops opponents from casting spells this turn; it counters nothing."""
    profile = build_default_profile(
        CardIdentity(oracle_name=name, type_line="Instant", oracle_text=oracle_text)
    )
    assert (CardRole.COUNTER in profile.roles) is is_counter
    if name == "Silence":
        assert CardRole.PROTECTION in profile.roles


def test_strength_for_absent_role_is_rejected() -> None:
    with pytest.raises(ValidationError):
        StructuralCardProfile(
            oracle_name="Invalid",
            roles=frozenset({CardRole.DRAW}),
            role_strengths={CardRole.RAMP: 1.0},
        )


def test_profile_generation_is_stable_across_python_hash_seeds(
    repo_root: Path, tmp_path: Path, subprocess_env: dict[str, str]
) -> None:
    sandbox = tmp_path / "profiles-root"
    for relative in ("data/cards/oracle_subset.json",):
        source = repo_root / relative
        target = sandbox / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    command = [
        sys.executable,
        "-c",
        "import sys, pathlib; "
        "from commander_lab.cards.catalog import CardCatalog; "
        "from commander_lab.engine.structural.profiles import StructuralProfileCatalog; "
        "root = pathlib.Path(sys.argv[1]) / 'data/cards'; "
        "StructuralProfileCatalog.from_card_catalog("
        "CardCatalog.from_json(root / 'oracle_subset.json')).save("
        "root / 'structural_role_profiles.json', data_as_of='2026-08-09', source_hash='x')",
        str(sandbox),
    ]

    outputs: list[bytes] = []
    for seed in ("1", "8675309"):
        environment = dict(subprocess_env)
        environment["PYTHONHASHSEED"] = seed
        subprocess.run(command, check=True, env=environment)
        outputs.append((sandbox / "data/cards/structural_role_profiles.json").read_bytes())

    assert outputs[0] == outputs[1]
