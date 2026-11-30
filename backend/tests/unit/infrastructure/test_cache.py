from ielts_agent.infrastructure.llm.cache import TTLCache


def test_cache_returns_value_and_can_be_cleared() -> None:
    cache = TTLCache[str](max_entries=2, ttl_seconds=60)
    cache.set("a", "first")

    assert cache.get("a") == "first"
    assert len(cache) == 1

    cache.clear()
    assert cache.get("a") is None


def test_cache_evicts_least_recently_used_item() -> None:
    cache = TTLCache[str](max_entries=2, ttl_seconds=60)
    cache.set("a", "a")
    cache.set("b", "b")
    assert cache.get("a") == "a"
    cache.set("c", "c")

    assert cache.get("a") == "a"
    assert cache.get("b") is None
    assert cache.get("c") == "c"

