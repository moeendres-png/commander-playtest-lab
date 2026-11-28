"""Unit tests for EFF-11 claim ledger and zero-REST head checks.
Refs #1973
"""

from pathlib import Path
from unittest.mock import patch

from scripts.claim_lane import ClaimLedger, get_main_head_sha


def test_get_main_head_sha_mocked():
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.stdout = "0a4e09b5a88b5184ce8193c898311e96d8488604\trefs/heads/main\n"
        sha = get_main_head_sha()
        assert sha == "0a4e09b5a88b5184ce8193c898311e96d8488604"


def test_claim_ledger_acquire_and_release(tmp_path: Path):
    ledger_file = tmp_path / "claims.json"
    ledger = ClaimLedger(ledger_path=ledger_file)

    # Acquire new claim
    assert ledger.acquire_claim("1973", "free-lane", "feat/test", "0a4e09b5a") is True

    # Re-acquire same claim by same lane succeeds
    assert ledger.acquire_claim("1973", "free-lane", "feat/test", "0a4e09b5a") is True

    # Acquire same claim by different lane fails
    assert ledger.acquire_claim("1973", "other-lane", "feat/other", "0a4e09b5a") is False

    # Release claim
    assert ledger.release_claim("1973", "free-lane") is True

    # After release, another lane can acquire
    assert ledger.acquire_claim("1973", "other-lane", "feat/other", "0a4e09b5a") is True
