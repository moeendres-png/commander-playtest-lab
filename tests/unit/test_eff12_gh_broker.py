"""Unit tests for EFF-12 GitHub Broker rate limiting and 429 discipline.
Refs #1973
"""

import time
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

from tools.gh_broker import TokenBucket, BrokerConfig, GitHubBroker


def test_token_bucket_basic():
    bucket = TokenBucket(rate_per_sec=10.0, burst=5)
    # Should allow burst immediately
    assert bucket.take(3) == 0.0
    assert bucket.take(2) == 0.0
    # Next take should wait
    wait = bucket.take(1)
    assert wait > 0.0


def test_token_bucket_refill():
    bucket = TokenBucket(rate_per_sec=100.0, burst=10)
    bucket.take(10)  # drain
    time.sleep(0.05)  # 5 tokens worth
    wait = bucket.take(3)
    assert wait == 0.0  # should have ~5 tokens available


def _make_http_error(code: int, headers: dict) -> HTTPError:
    """Create a mock HTTPError for testing."""
    return HTTPError("https://api.github.com/test", code, "Rate Limited", headers, None)


def _raiser(err):
    """Return a function that raises the given error when called."""
    def _raise(req):
        raise err
    return _raise


def test_broker_hard_stop_on_429():
    config = BrokerConfig(app_id="1", installation_id="1", private_key_path="/dev/null")
    broker = GitHubBroker(config)

    # Mock the token getter to avoid NotImplementedError
    broker._get_app_token = lambda: "fake-token"

    # Mock _do_request to raise 429
    err = _make_http_error(429, {"Retry-After": "60", "X-RateLimit-Reset": str(int(time.time()) + 60)})
    broker._do_request = _raiser(err)

    try:
        broker.get("/user")
        assert False, "Should have raised RuntimeError"
    except RuntimeError as e:
        assert "rate limit hit" in str(e)
        assert "without retry" in str(e)


def test_broker_hard_stop_on_403_secondary_limit():
    config = BrokerConfig(app_id="1", installation_id="1", private_key_path="/dev/null")
    broker = GitHubBroker(config)
    broker._get_app_token = lambda: "fake-token"

    # Mock _do_request to raise 403 with Retry-After (secondary limit)
    err = _make_http_error(403, {"Retry-After": "30"})
    broker._do_request = _raiser(err)

    try:
        broker.get("/user")
        assert False, "Should have raised RuntimeError"
    except RuntimeError as e:
        assert "rate limit hit" in str(e)
        assert "without retry" in str(e)


def test_broker_permission_403_distinguished():
    config = BrokerConfig(app_id="1", installation_id="1", private_key_path="/dev/null")
    broker = GitHubBroker(config)
    broker._get_app_token = lambda: "fake-token"

    # Mock _do_request to raise 403 WITHOUT Retry-After (permission denied)
    err = _make_http_error(403, {"X-RateLimit-Remaining": "100"})
    broker._do_request = _raiser(err)

    try:
        broker.get("/user")
        assert False, "Should have raised HTTPError"
    except HTTPError as e:
        # Should not be treated as rate limit - original HTTPError propagates
        assert e.code == 403
    except RuntimeError as e:
        # Should not be wrapped as rate limit
        assert "rate limit" not in str(e).lower()