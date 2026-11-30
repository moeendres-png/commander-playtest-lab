"""Unit tests for EFF-12 GitHub Broker (scripts/gh_broker.py).

Covers the App-token JWT flow (real RS256 signature, verified against the
generated public key), token caching, mutation pacing (>= 1 s serialised),
the 2-in-flight concurrency cap, ETag/304 handling, the strict 429 stop
discipline (record + owner alert) and the permission-403 triple condition.
Refs #1973
"""

import base64
import io
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError

import pytest
from scripts.gh_broker import (
    BrokerConfig,
    GitHubBroker,
    OwnerAlertError,
    RateLimitStop,
    build_app_jwt,
)


@pytest.fixture(scope="module")
def rsa_pem(tmp_path_factory) -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    path = tmp_path_factory.mktemp("keys") / "app.pem"
    path.write_text(pem, encoding="utf-8")
    return pem


def _b64d(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


def test_jwt_structure_and_signature(rsa_pem: str):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    token = build_app_jwt("12345", rsa_pem, now=1_700_000_000)
    header_b64, payload_b64, signature_b64 = token.split(".")
    header = json.loads(_b64d(header_b64))
    payload = json.loads(_b64d(payload_b64))
    assert header == {"alg": "RS256", "typ": "JWT"}
    assert payload["iss"] == "12345"
    assert payload["exp"] - payload["iat"] == 660
    key = serialization.load_pem_private_key(rsa_pem.encode(), password=None)
    key.public_key().verify(
        _b64d(signature_b64),
        f"{header_b64}.{payload_b64}".encode(),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )  # raises on a bad signature


class FakeResponse:
    def __init__(self, body: dict, status: int = 200, headers: dict | None = None):
        self._body = json.dumps(body).encode()
        self.status = status
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body


class FakeOpener:
    """Routes token exchange vs API calls; records everything."""

    def __init__(self, api_handler):
        self.api_handler = api_handler
        self.requests: list = []
        self.token_calls = 0
        self.in_flight = 0
        self.max_in_flight = 0
        self._lock = threading.Lock()

    def __call__(self, req, timeout=30):
        url = req.full_url
        headers = {k.lower(): v for k, v in req.header_items()}
        self.requests.append((url, headers, req.get_method()))
        if "access_tokens" in url:
            self.token_calls += 1
            expires = datetime.now(UTC) + timedelta(hours=1)
            return FakeResponse({"token": "installation-token", "expires_at": expires.isoformat()})
        with self._lock:
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            return self.api_handler(req, headers)
        finally:
            with self._lock:
                self.in_flight -= 1


def _broker(tmp_path: Path, opener, **overrides) -> GitHubBroker:
    key_file = tmp_path / "app.pem"
    if not key_file.exists():
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        key_file.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    config = BrokerConfig(
        app_id="1",
        installation_id="2",
        private_key_path=str(key_file),
        stop_log_path=tmp_path / "stops.jsonl",
    )
    broker = GitHubBroker(config, opener=opener, **overrides)
    return broker


def _http_error(code: int, headers: dict, body: str = "", msg: str = "err") -> HTTPError:
    return HTTPError("https://api.github.com/x", code, msg, headers, io.BytesIO(body.encode()))


def test_token_flow_and_caching(tmp_path: Path):
    opener = FakeOpener(lambda req, headers: FakeResponse({"ok": True}))
    broker = _broker(tmp_path, opener)
    assert broker.get("/user") == {"ok": True}
    assert broker.get("/user") == {"ok": True}
    assert opener.token_calls == 1  # cached across calls
    api_auth = [h.get("authorization") for u, h, m in opener.requests if "access_tokens" not in u]
    assert api_auth and all(a == "Bearer installation-token" for a in api_auth)
    versions = [
        h.get("x-github-api-version") for u, h, m in opener.requests if "access_tokens" not in u
    ]
    assert versions and all(v == "2022-11-28" for v in versions)


def test_mutation_pacing_serialises_with_one_second_gap(tmp_path: Path):
    opener = FakeOpener(lambda req, headers: FakeResponse({"ok": True}))
    now = [1000.0]
    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    broker = _broker(tmp_path, opener, clock=lambda: now[0], sleeper=fake_sleep)
    broker.get("/x")  # GETs are not mutation-paced
    broker.post("/x", {"a": 1})
    broker.post("/x", {"a": 2})
    broker.patch("/x", {"a": 3})
    assert sleeps, "second mutation must wait for the 1 s gap"
    assert all(s >= 0.99 for s in sleeps)


def test_concurrency_capped_at_two(tmp_path: Path):
    def slow(req, headers):
        time.sleep(0.05)
        return FakeResponse({"ok": True})

    opener = FakeOpener(slow)
    broker = _broker(tmp_path, opener)
    threads = [threading.Thread(target=broker.get, args=("/x",)) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert opener.max_in_flight <= 2


def test_etag_conditional_get_and_304(tmp_path: Path):
    calls = {"n": 0}

    def handler(req, headers):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResponse({"a": 1}, headers={"ETag": '"v1"'})
        assert headers.get("if-none-match") == '"v1"'
        raise _http_error(304, {}, msg="Not Modified")

    opener = FakeOpener(handler)
    broker = _broker(tmp_path, opener)
    assert broker.get("/repos/x") == {"a": 1}
    assert broker.get("/repos/x") == {"a": 1}  # served from the ETag cache


def test_etag_cache_invalidated_on_token_rotation(tmp_path: Path):
    """P3 (review 7247364970): a fresh token must not reuse old ETags."""
    calls = {"n": 0}

    def handler(req, headers):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResponse({"a": 1}, headers={"ETag": '"v1"'})
        # After rotation the broker must re-fetch unconditionally.
        assert headers.get("if-none-match") is None
        return FakeResponse({"a": 2}, headers={"ETag": '"v2"'})

    opener = FakeOpener(handler)
    broker = _broker(tmp_path, opener)
    assert broker.get("/repos/x") == {"a": 1}
    assert broker._etag_cache["/repos/x"][0] == '"v1"'
    broker._token_expires_at = 0.0  # force the next call to rotate the token
    assert broker.get("/repos/x") == {"a": 2}
    assert opener.token_calls == 2
    assert broker._etag_cache["/repos/x"][0] == '"v2"'


def test_rate_limit_headers_tracked(tmp_path: Path):
    opener = FakeOpener(
        lambda req, headers: FakeResponse(
            {"ok": True}, headers={"X-RateLimit-Remaining": "4999", "X-RateLimit-Reset": "42"}
        )
    )
    broker = _broker(tmp_path, opener)
    broker.get("/x")
    assert broker.last_rate_limit == {"remaining": "4999", "reset": "42"}


def test_hard_stop_on_429_records_stop(tmp_path: Path):
    def handler(req, headers):
        raise _http_error(429, {"Retry-After": "60", "X-RateLimit-Reset": "99"}, "rate limit")

    broker = _broker(tmp_path, FakeOpener(handler))
    with pytest.raises(RateLimitStop):
        broker.get("/x")
    lines = (tmp_path / "stops.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["status"] == 429 and record["retry_after"] == "60"


def test_owner_alert_after_three_consecutive_stops(tmp_path: Path):
    state = {"fail": True}

    def handler(req, headers):
        if state["fail"]:
            raise _http_error(429, {"Retry-After": "1"}, "rate limit")
        return FakeResponse({"ok": True})

    broker = _broker(tmp_path, FakeOpener(handler))
    for _ in range(2):
        with pytest.raises(RateLimitStop):
            broker.get("/x")
    state["fail"] = False
    broker.get("/x")  # a success resets the consecutive counter
    state["fail"] = True
    for _ in range(2):
        with pytest.raises(RateLimitStop):
            broker.get("/x")
    with pytest.raises(OwnerAlertError):
        broker.get("/x")


def test_permission_403_propagates_unchanged(tmp_path: Path):
    def handler(req, headers):
        raise _http_error(
            403, {"X-RateLimit-Remaining": "100"}, '{"message": "Forbidden"}', msg="Forbidden"
        )

    broker = _broker(tmp_path, FakeOpener(handler))
    with pytest.raises(HTTPError) as excinfo:
        broker.get("/x")
    assert excinfo.value.code == 403
    assert not (tmp_path / "stops.jsonl").exists()  # not recorded as a stop


def test_secondary_403_by_remaining_zero_is_a_stop(tmp_path: Path):
    def handler(req, headers):
        raise _http_error(403, {"X-RateLimit-Remaining": "0"}, "{}", msg="Forbidden")

    broker = _broker(tmp_path, FakeOpener(handler))
    with pytest.raises(RateLimitStop):
        broker.get("/x")


def test_secondary_403_by_error_string_is_a_stop(tmp_path: Path):
    def handler(req, headers):
        raise _http_error(
            403,
            {"X-RateLimit-Remaining": "5"},
            '{"message": "You have exceeded a secondary rate limit"}',
            msg="Forbidden",
        )

    broker = _broker(tmp_path, FakeOpener(handler))
    with pytest.raises(RateLimitStop):
        broker.get("/x")
