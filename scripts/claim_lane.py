"""EFF-11 — Main-Head-Checks and Lane-Claims without REST API dumps.

Uses `git ls-remote origin refs/heads/main` for zero-REST main-head checks
and manages a compact claim ledger (Option A/B format) without full issue comment dumps.
Refs #1973
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional


def get_main_head_sha(remote: str = "origin") -> str:
    """Fetch the latest main branch HEAD SHA using git ls-remote without REST calls."""
    cmd = ["git", "ls-remote", remote, "refs/heads/main"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    lines = res.stdout.strip().splitlines()
    if not lines:
        raise RuntimeError(f"Could not resolve refs/heads/main on remote '{remote}'")
    sha = lines[0].split()[0]
    return sha


class ClaimLedger:
    """Compact claim ledger manager for coordination without full-history REST dumps."""

    def __init__(self, ledger_path: Optional[Path] = None):
        self.ledger_path = ledger_path or Path(".claims_ledger.json")

    def load_claims(self) -> Dict[str, Any]:
        """Load local or fetched claims json."""
        if not self.ledger_path.exists():
            return {"version": 1, "claims": {}}
        try:
            with open(self.ledger_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"version": 1, "claims": {}}

    def save_claims(self, data: Dict[str, Any]) -> None:
        """Save claims atomically."""
        temp_path = self.ledger_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        temp_path.replace(self.ledger_path)

    def acquire_claim(self, issue_id: str, lane_id: str, branch: str, base_sha: str) -> bool:
        """Acquire a claim for an issue in a compact ledger."""
        data = self.load_claims()
        claims = data.setdefault("claims", {})
        if issue_id in claims and claims[issue_id].get("state") == "ACTIVE":
            existing = claims[issue_id]
            if existing.get("lane_id") != lane_id:
                return False  # Already claimed by another lane
        claims[issue_id] = {
            "lane_id": lane_id,
            "branch": branch,
            "base_sha": base_sha,
            "state": "ACTIVE",
        }
        self.save_claims(data)
        return True

    def release_claim(self, issue_id: str, lane_id: str) -> bool:
        """Release a claim for an issue."""
        data = self.load_claims()
        claims = data.get("claims", {})
        if issue_id in claims and claims[issue_id].get("lane_id") == lane_id:
            claims[issue_id]["state"] = "RELEASED"
            self.save_claims(data)
            return True
        return False


def main() -> None:
    """CLI entrypoint for claim_lane script."""
    if len(sys.argv) < 2:
        print("Usage: claim_lane.py [head|acquire|release] ...")
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "head":
        print(get_main_head_sha())
    elif cmd == "acquire" and len(sys.argv) >= 6:
        _, _, issue_id, lane_id, branch, base_sha = sys.argv[:6]
        ledger = ClaimLedger()
        ok = ledger.acquire_claim(issue_id, lane_id, branch, base_sha)
        print("ACQUIRED" if ok else "BLOCKED")
        sys.exit(0 if ok else 1)
    elif cmd == "release" and len(sys.argv) >= 4:
        _, _, issue_id, lane_id = sys.argv[:4]
        ledger = ClaimLedger()
        ok = ledger.release_claim(issue_id, lane_id)
        print("RELEASED" if ok else "NOT_FOUND")
    else:
        print("Invalid arguments")
        sys.exit(1)


if __name__ == "__main__":
    main()
