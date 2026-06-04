import time

from userinfobot.cache import SlidingWindowRateLimiter, TTLCache


def test_ttl_cache_expires_values():
    cache = TTLCache(ttl_seconds=0.1)
    cache.set("a", 1)

    assert cache.get("a") == 1
    time.sleep(0.12)
    assert cache.get("a") is None


def test_rate_limiter_blocks_after_limit():
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60)

    assert limiter.check("u").allowed is True
    assert limiter.check("u").allowed is True
    decision = limiter.check("u")

    assert decision.allowed is False
    assert decision.retry_after > 0
