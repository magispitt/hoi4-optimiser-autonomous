
from __future__ import annotations

from types import SimpleNamespace
import time

import pytest

from hoi4_campaign_orchestrator.persistent_optimizer_session import (
    PersistentOptimizerSession,
    PersistentOptimizerSessionError,
    PersistentSessionAudit,
)


class FakeBridge:
    opens = 0
    closes = 0
    def __init__(self, **kwargs):
        type(self).opens += 1
        self.kwargs = kwargs
        self._strategic_source_catalog = object()  # already warm; avoids real parser in unit tests
    def close(self):
        type(self).closes += 1


class FakeEngine:
    counter = 0
    def __init__(self, shared, prefix="x"):
        type(self).counter += 1
        self.instance_id = type(self).counter
        self.shared = shared
        self.prefix = prefix
        self.mutable = []
    def query(self, value):
        self.mutable.append(value)
        return (self.instance_id, self.prefix, value, tuple(self.mutable))


def _session():
    return PersistentOptimizerSession(
        compact_path="compact.json",
        hoi4_source="raw",
        shared_src="shared-src",
        bridge_factory=FakeBridge,
    )


def test_session_opens_one_shared_context_and_is_idempotent():
    FakeBridge.opens = FakeBridge.closes = 0
    session = _session()
    with pytest.raises(PersistentOptimizerSessionError):
        _ = session.shared
    session.open().open()
    assert session.is_open
    assert FakeBridge.opens == 1
    assert session.audit.session_opens == 1
    session.close()
    assert FakeBridge.closes == 1


def test_fresh_engine_never_reuses_mutable_query_object():
    FakeEngine.counter = 0
    with _session() as session:
        a = session.fresh_engine(FakeEngine, "p")
        b = session.fresh_engine(FakeEngine, "p")
        assert a is not b
        assert a.shared is b.shared is session.shared
        assert a.query(1)[-1] == (1,)
        assert b.query(2)[-1] == (2,)
        assert session.audit.fresh_engine_requests == 2


def test_run_fresh_constructs_new_engine_for_every_query():
    FakeEngine.counter = 0
    with _session() as session:
        one = session.run_fresh(FakeEngine, "query", "a", method_args=(10,))
        two = session.run_fresh(FakeEngine, "query", "a", method_args=(20,))
        assert one[0] != two[0]
        assert one[-1] == (10,)
        assert two[-1] == (20,)
        assert session.audit.query_runs == 2


def test_timing_is_nonsemantic_audit_data():
    a = PersistentSessionAudit(session_opens=1, fresh_engine_requests=2, query_runs=2)
    b = PersistentSessionAudit(session_opens=1, fresh_engine_requests=2, query_runs=2)
    a.query_seconds = 1.0
    b.query_seconds = 999.0
    assert a.semantic_dict() == b.semantic_dict()
    assert a.fingerprint == b.fingerprint
    assert a.to_dict()["timing"] != b.to_dict()["timing"]

