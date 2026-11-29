"""EFF-12 — GitHub API broker: App-token quota pool, pacing, ETags, 429 discipline.

All automated lane traffic goes through this broker instead of calling the
GitHub API independently:

- Authentication: a private GitHub App installation token (own 5,000 req/hour
  primary quota, separate from the owner's PAT). The JWT is signed locally
  (RS256, ``cryptography``) and exchanged for an installation token, cached
  until shortly before its 1-hour expiry. The app registration itself is an
  owner-side GitHub action (15 min, budgeted in the issue); the private key
  stays LOCAL_ONLY (path from env, value never logged or printed).
- Anti-burst pacing (GitHub best practice): mutations are serialised with at
  least 1 s between mutation starts, and at most 2 requests are in flight.
- ``X-GitHub-Api-Version`` is pinned; authoritative ``x-ratelimit-remaining``
  / ``x-ratelimit-reset`` response headers are tracked (never polled via
  ``GET /rate_limit``).
- Conditional GETs: ETags are cached per URL and sent as ``If-None-Match``;
  a 304 returns the cached body and costs no primary quota. The ETag cache
  is dropped whenever a fresh installation token is obtained (token
  rotation), so a cached body is never served under a new token.
- Strict house 429 discipline: on HTTP 429 or a secondary-rate-limit 403 the
  broker stops the attempt immediately — no retry, ever. The stop is recorded
  (timestamp, Retry-After, reset) to a local JSONL stop log so no queued lane
  fires into the cooldown window; after 3 consecutive stops the owner is
  alerted via ``OwnerAlertError``.
- Permission 403s are distinguished from rate-limit 403s by the documented
  triple condition (``x-ratelimit-remaining > 0``, no ``Retry-After``, no
  rate-limit error string) and are re-raised unchanged as configuration
  errors — never swallowed as rate limits.

Refs #1973
"""

import base64
import json
import os
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_VERSION = "2022-11-28"
_MUTATION_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class RateLimitStop(RuntimeError):
    """Hard stop on 429 / secondary-rate-limit 403. Never retried."""


class OwnerAlertError(RuntimeError):
    """Raised after the configured number of consecutive rate-limit stops."""


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def build_app_jwt(app_id: str, private_key_pem: str, now: float | None = None) -> str:
    """RS256-signed GitHub App JWT (iat backdated 60 s, exp +10 min)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    issued = int(now if now is not None else time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {"iss": app_id, "iat": issued - 60, "exp": issued + 600}
    signing_input = (
        f"{_b64url(json.dumps(header).encode())}.{_b64url(json.dumps(payload).encode())}"
    )
    key = serialization.load_pem_private_key(private_key_pem.encode(), password=None)
    signature = key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input}.{_b64url(signature)}"


@dataclass
class BrokerConfig:
    """Configuration for the GitHub API broker."""

    app_id: str
    installation_id: str
    private_key_path: str
    api_base: str = "https://api.github.com"
    mutation_interval_sec: float = 1.0
    max_in_flight: int = 2
    alert_after_stops: int = 3
    stop_log_path: Path | None = None


def _header(headers: Any, name: str) -> str | None:
    if headers is None:
        return None
    try:
        value = headers.get(name)
    except Exception:
        return None
    return value if value is not None else None


@dataclass
class GitHubBroker:
    """Local GitHub API broker with strict 429 discipline."""

    config: BrokerConfig
    opener: Callable[..., Any] = field(default=urlopen, repr=False)
    clock: Callable[[], float] = field(default=time.monotonic, repr=False)
    wall_clock: Callable[[], float] = field(default=time.time, repr=False)
    sleeper: Callable[[float], None] = field(default=time.sleep, repr=False)

    def __post_init__(self) -> None:
        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._semaphore = threading.Semaphore(self.config.max_in_flight)
        self._mutation_lock = threading.Lock()
        self._last_mutation_start: float | None = None
        self._etag_cache: dict[str, tuple[str, Any]] = {}
        self._consecutive_stops = 0
        self.last_rate_limit: dict[str, str | None] = {"remaining": None, "reset": None}
        if self.config.stop_log_path is None:
            self.config.stop_log_path = (
                Path.home() / ".local" / "state" / "gh_broker" / "stops.jsonl"
            )

    # -- token --------------------------------------------------------------
    def _get_app_token(self) -> str:
        """Installation token, cached until 5 min before expiry."""
        now = self.wall_clock()
        if self._token and now < self._token_expires_at - 300:
            return self._token
        pem = Path(self.config.private_key_path).read_text(encoding="utf-8")
        jwt_token = build_app_jwt(self.config.app_id, pem, now=now)
        url = (
            f"{self.config.api_base}/app/installations/{self.config.installation_id}/access_tokens"
        )
        req = Request(
            url,
            data=b"",
            headers={
                "Authorization": f"Bearer {jwt_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": API_VERSION,
            },
            method="POST",
        )
        try:
            resp = self.opener(req, timeout=30)
            body = json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            raise RuntimeError(
                f"GitHub App token exchange failed (HTTP {e.code}); "
                "check app id, installation id and private key."
            ) from e
        except URLError as e:
            raise RuntimeError(f"GitHub App token exchange network error: {e}") from e
        token = body.get("token")
        if not token:
            raise RuntimeError("GitHub App token exchange returned no token")
        self._token = token
        # Token rotation: ETags were validated under the previous token, so
        # the cached bodies must not answer a 304 under the new one.
        self._etag_cache.clear()
        expires_at = body.get("expires_at")
        if isinstance(expires_at, str):
            try:
                from datetime import datetime

                self._token_expires_at = datetime.fromisoformat(
                    expires_at.replace("Z", "+00:00")
                ).timestamp()
            except ValueError:
                self._token_expires_at = now + 3600
        else:
            self._token_expires_at = now + 3600
        return token

    # -- pacing ---------------------------------------------------------------
    def _pace(self, method: str) -> None:
        if method not in _MUTATION_METHODS:
            return
        with self._mutation_lock:
            now = self.clock()
            if self._last_mutation_start is not None:
                wait = self.config.mutation_interval_sec - (now - self._last_mutation_start)
                if wait > 0:
                    self.sleeper(wait)
                    now = self.clock()
            self._last_mutation_start = now

    # -- stop discipline ------------------------------------------------------
    def _record_stop(
        self, status: int, retry_after: str | None, reset: str | None, path: str
    ) -> None:
        record = {
            "ts": self.wall_clock(),
            "status": status,
            "retry_after": retry_after,
            "x_ratelimit_reset": reset,
            "path": path,
        }
        try:
            log_path = self.config.stop_log_path
            assert log_path is not None
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception:
            pass  # recording must never mask the stop itself
        self._consecutive_stops += 1

    def _handle_http_error(self, e: HTTPError, path: str) -> Any:
        cached = self._etag_cache.get(path)
        if e.code == 304 and cached is not None:
            return cached[1]
        retry_after = _header(e.headers, "Retry-After")
        remaining = _header(e.headers, "X-RateLimit-Remaining")
        reset = _header(e.headers, "X-RateLimit-Reset")
        body_text = ""
        try:
            raw = e.read()
            if raw:
                body_text = raw.decode("utf-8", errors="replace")
        except Exception:
            body_text = ""
        error_text = f"{getattr(e, 'msg', '')} {body_text}".lower()
        is_rate_limit = e.code == 429 or (
            e.code == 403
            and (
                retry_after is not None
                or (remaining is not None and remaining.strip() == "0")
                or "rate limit" in error_text
            )
        )
        if not is_rate_limit:
            raise e  # permission/config 403: unchanged, fail fast
        self._record_stop(e.code, retry_after, reset, path)
        message = (
            f"GitHub rate limit hit (HTTP {e.code}) on {path}. "
            f"Retry-After: {retry_after}, Reset: {reset}. "
            "Broker stops immediately without retry."
        )
        if self._consecutive_stops >= self.config.alert_after_stops:
            raise OwnerAlertError(
                f"OWNER ALERT: {self._consecutive_stops} consecutive rate-limit stops. " + message
            )
        raise RateLimitStop(message)

    # -- requests ---------------------------------------------------------------
    def _do_request(self, req: Request):
        """Hook for test injection; calls the configured opener in production."""
        return self.opener(req, timeout=30)

    def request(
        self,
        method: str,
        path: str,
        data: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Make a GitHub API request through the broker (see module docstring)."""
        method = method.upper()
        with self._semaphore:
            self._pace(method)
            token = self._get_app_token()
            url = f"{self.config.api_base}{path}"
            req_headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": API_VERSION,
            }
            if headers:
                req_headers.update(headers)
            if method == "GET":
                cached = self._etag_cache.get(path)
                if cached is not None:
                    req_headers.setdefault("If-None-Match", cached[0])
            body = json.dumps(data).encode() if data is not None else None
            req = Request(url, data=body, headers=req_headers, method=method)
            try:
                resp = self._do_request(req)
            except HTTPError as e:
                return self._handle_http_error(e, path)
            except URLError as e:
                raise RuntimeError(f"Network error: {e}") from e
            status = getattr(resp, "status", 200)
            if status == 304:
                cached = self._etag_cache.get(path)
                if cached is not None:
                    return cached[1]
                raise RuntimeError(f"Unexpected 304 for uncached path {path}")
            self.last_rate_limit = {
                "remaining": _header(resp.headers, "X-RateLimit-Remaining"),
                "reset": _header(resp.headers, "X-RateLimit-Reset"),
            }
            raw = resp.read() if hasattr(resp, "read") else b""
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
            if method == "GET":
                etag = _header(resp.headers, "ETag")
                if etag:
                    self._etag_cache[path] = (etag, parsed)
            self._consecutive_stops = 0
            return parsed

    def get(self, path: str, headers: dict[str, str] | None = None) -> Any:
        return self.request("GET", path, headers=headers)

    def post(self, path: str, data: dict, headers: dict[str, str] | None = None) -> Any:
        return self.request("POST", path, data=data, headers=headers)

    def patch(self, path: str, data: dict, headers: dict[str, str] | None = None) -> Any:
        return self.request("PATCH", path, data=data, headers=headers)

    def delete(self, path: str, headers: dict[str, str] | None = None) -> Any:
        return self.request("DELETE", path, headers=headers)


def main(argv: list | None = None) -> int:
    """CLI: gh_broker.py METHOD PATH [JSON_BODY] — config from env."""
    args = list(sys.argv[1:] if argv is None else argv)
    app_id = os.environ.get("GITHUB_APP_ID")
    installation_id = os.environ.get("GITHUB_INSTALLATION_ID")
    key_path = os.environ.get("GITHUB_PRIVATE_KEY_PATH")
    if len(args) < 2 or not (app_id and installation_id and key_path):
        print(
            "Usage: gh_broker.py METHOD PATH [JSON_BODY]\n"
            "Requires env: GITHUB_APP_ID, GITHUB_INSTALLATION_ID, GITHUB_PRIVATE_KEY_PATH",
            file=sys.stderr,
        )
        return 1
    broker = GitHubBroker(
        BrokerConfig(app_id=app_id, installation_id=installation_id, private_key_path=key_path)
    )
    data = json.loads(args[2]) if len(args) >= 3 else None
    try:
        result = broker.request(args[0], args[1], data=data)
    except OwnerAlertError as e:
        print(str(e), file=sys.stderr)
        return 3
    except RateLimitStop as e:
        print(str(e), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
