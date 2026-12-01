"""Tests for #1556: Playgroup Wave-1 validation and reference export."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import import_playgroup_wave1  # noqa: E402


def test_repo_playgroup_csv_validates_with_cc_by_and_cohort(tmp_path: Path) -> None:
    """Repo Playgroup CSV exports deterministically with CC BY 4.0 and cohort metadata."""
    csv_path = (
        REPO_ROOT / "data" / "research" / "deckbuilder_1655" / "playgroup_commander_stats.csv"
    )
    out_path = tmp_path / "playgroup_ref.json"
    res = import_playgroup_wave1.export_reference(csv_path, out_path)
    payload = json.loads(out_path.read_text(encoding="utf-8"))
    assert res["status"] == "PASS"
    assert payload["total_rows"] == 107
    assert payload["usable_rows"] > 0
    assert payload["cohort"] == "playgroup_bewertete_sitze"
    assert payload["license"] == "CC BY 4.0"


def test_forbidden_personal_or_price_fields_rejected() -> None:
    """Personal/price fields fail closed with ValueError."""
    with pytest.raises(ValueError, match="forbidden personal/price fields"):
        import_playgroup_wave1.validate_and_normalize_rows(
            [
                {
                    "commander_id": 2143,
                    "commander_name": "Chulane, Teller of Tales",
                    "playgroup_url": "https://playgroup.gg/commanders/2143",
                    "games_count": 100,
                    "games_won": 35,
                    "eur": "12.50",
                }
            ],
            source_name="test.jsonl",
        )
    assert "eur" in import_playgroup_wave1.FORBIDDEN_FIELDS


def test_wins_gt_games_and_placeholders_excluded_from_usable() -> None:
    """Source defects (wins > games) and negative placeholder IDs are counted, not usable."""
    summary = import_playgroup_wave1.validate_and_normalize_rows(
        [
            {
                "commander_id": -2,
                "commander_name": "Unknown",
                "playgroup_url": "https://playgroup.gg/commanders/-2",
                "games_count": 50,
                "games_won": 10,
            },
            {
                "commander_id": 99,
                "commander_name": "Defect",
                "playgroup_url": "https://playgroup.gg/commanders/99",
                "games_count": 5,
                "games_won": 7,
            },
            {
                "commander_id": 2143,
                "commander_name": "Chulane, Teller of Tales",
                "playgroup_url": "https://playgroup.gg/commanders/2143",
                "games_count": 1117,
                "games_won": 454,
            },
        ],
        source_name="staging.jsonl",
    )
    assert summary["total_rows"] == 3
    assert summary["usable_rows"] == 1
    assert summary["defective_wins_gt_games"] == 1
    assert summary["placeholder_rows"] == 1
    assert summary["chulane"] is not None
