
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pytest

from hoi4_campaign_orchestrator.exact_owner_transition_cache import (
    ExactOwnerTransitionCache,
    ExactOwnerTransitionCacheError,
)


def test_identical_complete_dependency_is_evaluated_once():
    cache = ExactOwnerTransitionCache()
    calls = 0
    def compute():
        nonlocal calls; calls += 1
        return {"continuation": {"day": 5}, "history": [1, 2]}
    payload = {"start": "1936-01-01", "end": "1936-01-05", "state": {"pp": 10.0}}
    a = cache.call("macro", payload, compute)
    b = cache.call("macro", payload, compute)
    assert a == b and calls == 1
    row = cache.audit().owners[0]
    assert (row.request_count, row.evaluation_count, row.cache_hit_count, row.distinct_dependency_count) == (2, 1, 1, 1)


def test_changed_future_relevant_input_misses_cache():
    cache = ExactOwnerTransitionCache(); calls = 0
    def compute():
        nonlocal calls; calls += 1; return {"n": calls}
    a = cache.call("research", {"end": "1936-06-01", "continuation": {"progress": 1}}, compute)
    b = cache.call("research", {"end": "1936-06-02", "continuation": {"progress": 1}}, compute)
    c = cache.call("research", {"end": "1936-06-02", "continuation": {"progress": 2}}, compute)
    assert calls == 3 and len({a["n"], b["n"], c["n"]}) == 3
    assert cache.audit().cache_hit_count == 0


def test_owner_namespace_prevents_cross_owner_reuse():
    cache = ExactOwnerTransitionCache(); calls = 0
    def compute():
        nonlocal calls; calls += 1; return {"call": calls}
    payload = {"same": True}
    a = cache.call("macro", payload, compute)
    b = cache.call("force", payload, compute)
    assert a != b and calls == 2


def test_cached_result_is_rematerialized_for_mutation_isolation():
    cache = ExactOwnerTransitionCache(); calls = 0
    def compute():
        nonlocal calls; calls += 1; return {"nested": {"x": [1, 2, 3]}}
    a = cache.call("macro", {"k": 1}, compute)
    a["nested"]["x"].append(99)
    b = cache.call("macro", {"k": 1}, compute)
    assert b == {"nested": {"x": [1, 2, 3]}} and calls == 1


def test_disabled_cache_preserves_semantics_but_evaluates_every_request():
    cache = ExactOwnerTransitionCache(enabled=False); calls = 0
    def compute():
        nonlocal calls; calls += 1; return {"value": 7}
    for _ in range(4): assert cache.call("strategic", {"x": 1}, compute) == {"value": 7}
    audit = cache.audit()
    assert calls == 4 and audit.request_count == 4 and audit.evaluation_count == 4 and audit.cache_hit_count == 0
    assert audit.distinct_dependency_count == 1


def test_dates_sets_dataclasses_and_to_dict_objects_canonicalize_exactly():
    @dataclass(frozen=True)
    class Row:
        x: int
    class Obj:
        def to_dict(self): return {"b": 2, "a": 1}
    cache = ExactOwnerTransitionCache(); calls = 0
    def compute():
        nonlocal calls; calls += 1; return {"ok": True}
    p1 = {"d": date(1936, 1, 1), "s": {"b", "a"}, "r": Row(3), "o": Obj()}
    p2 = {"o": Obj(), "r": Row(3), "s": {"a", "b"}, "d": date(1936, 1, 1)}
    assert cache.call("x", p1, compute) == cache.call("x", p2, compute)
    assert calls == 1


def test_unsupported_dependency_type_fails_closed():
    cache = ExactOwnerTransitionCache()
    with pytest.raises(ExactOwnerTransitionCacheError, match="cannot canonically bind"):
        cache.call("x", {"bad": object()}, lambda: {"ok": True})


def test_non_object_dependency_payload_fails_closed():
    cache = ExactOwnerTransitionCache()
    with pytest.raises(ExactOwnerTransitionCacheError):
        cache.call("x", [1, 2], lambda: {"ok": True})  # type: ignore[arg-type]


def test_audit_owner_order_and_fingerprint_are_deterministic_ignoring_timing():
    a = ExactOwnerTransitionCache(); b = ExactOwnerTransitionCache()
    for cache in (a, b):
        cache.call("z", {"x": 2}, lambda: {"v": 2})
        cache.call("a", {"x": 1}, lambda: {"v": 1})
        cache.call("a", {"x": 1}, lambda: {"v": 1})
    aa, bb = a.audit(), b.audit()
    assert [x.owner_id for x in aa.owners] == ["a", "z"]
    assert aa.fingerprint == bb.fingerprint
    assert aa.identity_dict() == bb.identity_dict()


def test_multiowner_accounting():
    cache = ExactOwnerTransitionCache()
    for i in range(5): cache.call("research", {"i": i % 2}, lambda i=i: {"i": i % 2})
    for i in range(6): cache.call("macro", {"i": i % 3}, lambda i=i: {"i": i % 3})
    audit = cache.audit()
    assert audit.request_count == 11
    assert audit.evaluation_count == 5
    assert audit.cache_hit_count == 6
    assert audit.distinct_dependency_count == 5
    assert abs(audit.reuse_ratio - 6/11) < 1e-15


def test_clear_resets_cache_and_audit():
    cache = ExactOwnerTransitionCache()
    cache.call("x", {"a": 1}, lambda: {"b": 2})
    cache.clear()
    assert cache.audit().request_count == 0
    calls = 0
    def fn():
        nonlocal calls; calls += 1; return {"b": 2}
    cache.call("x", {"a": 1}, fn)
    assert calls == 1


def test_result_dataclass_is_serialized_losslessly():
    @dataclass(frozen=True)
    class Result:
        x: int
        y: tuple[int, ...]
    cache = ExactOwnerTransitionCache()
    assert cache.call("force", {"x": 1}, lambda: Result(3, (4, 5))) == {"x": 3, "y": [4, 5]}


def test_output_serialization_failure_is_fail_closed():
    cache = ExactOwnerTransitionCache()
    with pytest.raises(ExactOwnerTransitionCacheError, match="cannot be canonically serialized"):
        cache.call("x", {"a": 1}, lambda: object())


def test_shared_proxy_reuses_exact_research_and_macro_calls():
    from hoi4_campaign_orchestrator.exact_owner_transition_cache import ExactOwnerCachedSharedProxy
    class FakeShared:
        def __init__(self): self.research_calls = 0; self.macro_calls = 0; self.marker = "delegated"
        def research_dynamic(self, schedule, payload, continuation=None):
            self.research_calls += 1
            return {"continuation_state": {"n": self.research_calls}, "payload": payload}
        def macro_dynamic(self, schedule, payload, continuation=None, economy_events=()):
            self.macro_calls += 1
            return {"continuation_state": {"n": self.macro_calls}, "payload": payload}
    base = FakeShared(); proxy = ExactOwnerCachedSharedProxy(base)
    r1 = proxy.research_dynamic([("1936-01-01", {"x": 1})], {"end_date": "1936-02-01"}, {"p": 2})
    r2 = proxy.research_dynamic([("1936-01-01", {"x": 1})], {"end_date": "1936-02-01"}, {"p": 2})
    m1 = proxy.macro_dynamic([("1936-01-01", {"x": 1})], {"end_date": "1936-02-01"}, {"p": 2}, ())
    m2 = proxy.macro_dynamic([("1936-01-01", {"x": 1})], {"end_date": "1936-02-01"}, {"p": 2}, ())
    assert r1 == r2 and m1 == m2
    assert (base.research_calls, base.macro_calls) == (1, 1)
    assert proxy.marker == "delegated"
    audit = proxy.transition_cache.audit()
    assert audit.request_count == 4 and audit.evaluation_count == 2 and audit.cache_hit_count == 2


def test_shared_proxy_changed_continuation_cannot_reuse():
    from hoi4_campaign_orchestrator.exact_owner_transition_cache import ExactOwnerCachedSharedProxy
    class FakeShared:
        def __init__(self): self.calls = 0
        def research_dynamic(self, schedule, payload, continuation=None):
            self.calls += 1; return {"call": self.calls}
    base = FakeShared(); proxy = ExactOwnerCachedSharedProxy(base)
    a = proxy.research_dynamic([], {"end_date": "1936-01-02"}, {"progress": 1})
    b = proxy.research_dynamic([], {"end_date": "1936-01-02"}, {"progress": 2})
    assert a != b and base.calls == 2

