"""tests/test_redis_cache.py — Unit tests for the shared Redis caching layer."""

import json

import pytest
from unittest.mock import MagicMock, patch

from shared.redis.cache import (
    cache_get,
    cache_set,
    cache_delete,
    cache_invalidate_pattern,
    cache_aside,
)
from shared.redis.keys import CacheKey
from shared.redis.config import TTL

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_redis():
    """Patch get_redis_client to return a mock Redis instance."""
    with patch("shared.redis.cache.get_redis_client") as mock_factory:
        mock_client = MagicMock()
        mock_factory.return_value = mock_client
        yield mock_client


# ---------------------------------------------------------------------------
# cache_get
# ---------------------------------------------------------------------------


def test_cache_get_returns_deserialized_value(mock_redis):
    mock_redis.get.return_value = json.dumps({"name": "Alice"})
    result = cache_get("profile:abc")
    assert result == {"name": "Alice"}
    mock_redis.get.assert_called_once_with("profile:abc")


def test_cache_get_returns_none_on_miss(mock_redis):
    mock_redis.get.return_value = None
    assert cache_get("profile:missing") is None


def test_cache_get_returns_none_on_redis_error(mock_redis):
    import redis

    mock_redis.get.side_effect = redis.RedisError("connection lost")
    assert cache_get("profile:abc") is None


# ---------------------------------------------------------------------------
# cache_set
# ---------------------------------------------------------------------------


def test_cache_set_stores_json_with_ttl(mock_redis):
    result = cache_set("job:xyz", {"title": "Engineer"}, ttl=300)
    assert result is True
    mock_redis.setex.assert_called_once_with(
        "job:xyz", 300, json.dumps({"title": "Engineer"})
    )


def test_cache_set_handles_datetime_via_default_str(mock_redis):
    """Values containing non-JSON-native types should be serialized via str()."""
    from datetime import datetime

    ts = datetime(2026, 1, 1, 12, 0, 0)
    result = cache_set("key", {"ts": ts}, ttl=60)
    assert result is True
    payload = json.loads(mock_redis.setex.call_args[0][2])
    assert payload["ts"] == "2026-01-01 12:00:00"


def test_cache_set_returns_false_on_error(mock_redis):
    import redis

    mock_redis.setex.side_effect = redis.RedisError("write failed")
    assert cache_set("key", "value") is False


# ---------------------------------------------------------------------------
# cache_delete
# ---------------------------------------------------------------------------


def test_cache_delete_returns_true_when_key_existed(mock_redis):
    mock_redis.delete.return_value = 1
    assert cache_delete("profile:abc") is True


def test_cache_delete_returns_false_when_key_missing(mock_redis):
    mock_redis.delete.return_value = 0
    assert cache_delete("profile:missing") is False


# ---------------------------------------------------------------------------
# cache_invalidate_pattern
# ---------------------------------------------------------------------------


def test_invalidate_pattern_deletes_matching_keys(mock_redis):
    # Simulate SCAN returning keys in one batch, then done (cursor=0)
    mock_redis.scan.return_value = (0, [b"job_search:aaa", b"job_search:bbb"])
    mock_redis.delete.return_value = 2

    deleted = cache_invalidate_pattern("job_search:*")
    assert deleted == 2
    mock_redis.scan.assert_called_once_with(cursor=0, match="job_search:*", count=100)
    mock_redis.delete.assert_called_once_with(b"job_search:aaa", b"job_search:bbb")


def test_invalidate_pattern_handles_empty_keyspace(mock_redis):
    mock_redis.scan.return_value = (0, [])
    assert cache_invalidate_pattern("nonexistent:*") == 0


# ---------------------------------------------------------------------------
# cache_aside
# ---------------------------------------------------------------------------


def test_cache_aside_returns_cached_value_on_hit(mock_redis):
    mock_redis.get.return_value = json.dumps({"cached": True})
    loader = MagicMock()

    result = cache_aside("key", loader, ttl=60)
    assert result == {"cached": True}
    loader.assert_not_called()


def test_cache_aside_calls_loader_on_miss_and_caches(mock_redis):
    mock_redis.get.return_value = None
    loader = MagicMock(return_value={"from": "db"})

    result = cache_aside("key", loader, ttl=120)
    assert result == {"from": "db"}
    loader.assert_called_once()
    mock_redis.setex.assert_called_once_with("key", 120, json.dumps({"from": "db"}))


def test_cache_aside_does_not_cache_none_from_loader(mock_redis):
    mock_redis.get.return_value = None
    loader = MagicMock(return_value=None)

    result = cache_aside("key", loader)
    assert result is None
    mock_redis.setex.assert_not_called()


def test_cache_aside_falls_through_on_redis_error(mock_redis):
    """If Redis is down, loader is still called — fail-open behavior."""
    import redis

    mock_redis.get.side_effect = redis.RedisError("unreachable")
    loader = MagicMock(return_value={"from": "db"})

    result = cache_aside("key", loader)
    assert result == {"from": "db"}
    loader.assert_called_once()


# ---------------------------------------------------------------------------
# CacheKey
# ---------------------------------------------------------------------------


def test_cache_key_profile():
    assert CacheKey.profile("abc-123") == "profile:abc-123"


def test_cache_key_job():
    assert CacheKey.job("def-456") == "job:def-456"


def test_cache_key_recruiter():
    assert CacheKey.recruiter("ghi-789") == "recruiter:ghi-789"


def test_cache_key_member_dashboard():
    assert CacheKey.member_dashboard("abc") == "dashboard:member:abc"


def test_cache_key_recruiter_dashboard():
    assert CacheKey.recruiter_dashboard("xyz") == "dashboard:recruiter:xyz"


def test_cache_key_job_search_deterministic():
    """Same params in any order produce the same key."""
    k1 = CacheKey.job_search(keyword="python", location="NYC", limit=20)
    k2 = CacheKey.job_search(location="NYC", limit=20, keyword="python")
    assert k1 == k2
    assert k1.startswith("job_search:")


def test_cache_key_job_search_ignores_none():
    """None-valued params are stripped so they don't affect the hash."""
    k1 = CacheKey.job_search(keyword="python", location=None)
    k2 = CacheKey.job_search(keyword="python")
    assert k1 == k2


def test_cache_key_different_params_differ():
    k1 = CacheKey.job_search(keyword="python")
    k2 = CacheKey.job_search(keyword="java")
    assert k1 != k2


def test_pattern_member_returns_scoped_keys():
    """pattern_member should return specific key prefixes, not a wildcard."""
    keys = CacheKey.pattern_member("abc-123")
    assert isinstance(keys, tuple)
    assert "profile:abc-123" in keys
    assert "dashboard:member:abc-123" in keys
    # Must NOT contain a bare wildcard like *:abc-123
    for k in keys:
        assert "*" not in k


def test_pattern_job_returns_scoped_keys():
    keys = CacheKey.pattern_job("job-456")
    assert isinstance(keys, tuple)
    assert "job:job-456" in keys
    for k in keys:
        assert "*" not in k


# ---------------------------------------------------------------------------
# TTL config
# ---------------------------------------------------------------------------


def test_ttl_values_are_positive_ints():
    for name, seconds in TTL.items():
        assert isinstance(seconds, int), f"TTL[{name}] should be int"
        assert seconds > 0, f"TTL[{name}] should be positive"
