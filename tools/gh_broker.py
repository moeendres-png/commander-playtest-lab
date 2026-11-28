"""EFF-12 — GitHub API Broker with GitHub App quota pool and strict 429 discipline.

Routes all GitHub API traffic through a local broker with token bucket pacing.
Implements hard stop on HTTP 429 without retries per AGENTS.md §12/§13.
Refs #1973
"""

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass
class BrokerConfig:
    """Configuration for the GitHub API broker."""
    app_id: str
    installation_id: str
    private_key_path: str
    rate_limit_per_hour: int = 5000
    burst_allowance: int = 100


class TokenBucket:
    """Simple token bucket rate limiter."""

    def __init__(self, rate_per_sec: float, burst: int):
        self.rate_per_sec = rate_per_sec
        self.burst = burst
        self.tokens = float(burst)
        self.last_update = time.monotonic()

    def take(self, tokens: int = 1) -> float:
        """Take tokens, returning wait time in seconds if insufficient."""
        now = time.monotonic()
        elapsed = now - self.last_update
        self.tokens = min(self.burst, self.tokens + elapsed * self.rate_per_sec)
        self.last_update = now

        if self.tokens >= tokens:
            self.tokens -= tokens
            return 0.0

        deficit = tokens - self.tokens
        wait_time = deficit / self.rate_per_sec
        self.tokens = 0.0
        return wait_time


class GitHubBroker:
    """Local GitHub API broker with strict 429 discipline."""

    def __init__(self, config: BrokerConfig):
        self.config = config
        self.bucket = TokenBucket(config.rate_limit_per_hour / 3600.0, config.burst_allowance)
        self.token: Optional[str] = None
        self.token_expires_at = 0

    def _get_app_token(self) -> str:
        """Fetch GitHub App installation token (stub - requires actual JWT flow)."""
        # This is a stub. Real implementation would:
        # 1. Generate JWT signed with app private key
        # 2. POST to /app/installations/{installation_id}/access_tokens
        # 3. Return the token
        if self.token and time.time() < self.token_expires_at - 60:
            return self.token
        raise NotImplementedError("App token generation not implemented - requires GitHub App setup")

    def _do_request(self, req: Request):
        """Hook for test injection; calls real urlopen in production."""
        return urlopen(req, timeout=30)

    def request(self, method: str, path: str, data: Optional[Dict] = None,
                headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Make a GitHub API request through the broker."""
        wait = self.bucket.take()
        if wait > 0:
            time.sleep(wait)

        token = self._get_app_token()
        url = f"https://api.github.com{path}"
        req_headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if headers:
            req_headers.update(headers)

        body = json.dumps(data).encode() if data else None
        req = Request(url, data=body, headers=req_headers, method=method)

        try:
            resp = self._do_request(req)
            # Consume rate limit headers for monitoring
            remaining = resp.headers.get("X-RateLimit-Remaining")
            reset = resp.headers.get("X-RateLimit-Reset")
            return json.load(resp)
        except HTTPError as e:
            # Hard stop on 429 and 403 WITH Retry-After (secondary rate limit)
            # Distinguish from permission 403 (no Retry-After, X-RateLimit-Remaining > 0)
            is_rate_limit = e.code == 429 or (e.code == 403 and e.headers.get("Retry-After"))
            if is_rate_limit:
                retry_after = e.headers.get("Retry-After")
                reset = e.headers.get("X-RateLimit-Reset")
                raise RuntimeError(
                    f"GitHub rate limit hit (HTTP {e.code}). "
                    f"Retry-After: {retry_after}, Reset: {reset}. "
                    "Broker stops immediately without retry."
                )
            raise
        except URLError as e:
            raise RuntimeError(f"Network error: {e}")

    def get(self, path: str, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        return self.request("GET", path, headers=headers)

    def post(self, path: str, data: Dict, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        return self.request("POST", path, data=data, headers=headers)

    def patch(self, path: str, data: Dict, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        return self.request("PATCH", path, data=data, headers=headers)

    def delete(self, path: str, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        return self.request("DELETE", path, headers=headers)


def main():
    """CLI stub for broker."""
    print("GitHub Broker - requires GitHub App configuration")
    print("Set GITHUB_APP_ID, GITHUB_INSTALLATION_ID, GITHUB_PRIVATE_KEY_PATH env vars")


if __name__ == "__main__":
    main()