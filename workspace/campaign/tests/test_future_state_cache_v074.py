from hoi4_campaign_orchestrator.future_state_cache import (
    ExactFutureStateCache,
    future_state_fingerprint,
)


def test_canonical_mapping_order_has_same_identity():
    assert future_state_fingerprint({"a": 1, "b": [2, 3]}) == future_state_fingerprint({"b": [2, 3], "a": 1})


def test_identical_state_reuses_one_factory_call():
    cache = ExactFutureStateCache()
    calls = []
    first = cache.get_or_compute({"date": "1936-07-01", "pp": 100}, lambda: calls.append(1) or {"value": 7})
    second = cache.get_or_compute({"pp": 100, "date": "1936-07-01"}, lambda: calls.append(2) or {"value": 9})
    assert first == second == {"value": 7}
    assert calls == [1]
    assert cache.misses == 1
    assert cache.hits == 1
    assert cache.size == 1


def test_distinct_state_does_not_merge():
    cache = ExactFutureStateCache()
    cache.get_or_compute({"pp": 100}, lambda: "a")
    cache.get_or_compute({"pp": 101}, lambda: "b")
    assert cache.size == 2
    assert cache.misses == 2
    assert cache.hits == 0


def test_disabled_mode_is_an_explicit_uncached_semantic_oracle():
    cache = ExactFutureStateCache(enabled=False)
    calls = []
    assert cache.get_or_compute({"a": 1}, lambda: calls.append(1) or "x") == "x"
    assert cache.get_or_compute({"a": 1}, lambda: calls.append(2) or "y") == "y"
    assert calls == [1, 2]
    assert cache.hits == cache.misses == cache.size == 0
    assert cache.bypasses == cache.requests == 2
