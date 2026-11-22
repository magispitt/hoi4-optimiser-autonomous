

from __future__ import annotations

import json
from copy import deepcopy

import pytest

from hoi4_campaign_orchestrator.country_policy import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyAxisOption,
    CountryPolicyCandidate,
    CountryPolicyObjective,
    CountryPolicyUniverse,
    SimpleCountryPolicyRequest,
    _recursive_policy_rows,
)
from hoi4_campaign_orchestrator.country_policy_factorized import (
    CountryPolicyEvaluationShard,
    CountryPolicyFactorizationError,
    ExactSharedCallOwnerAudit,
    ExactSharedDependencyAudit,
    _ExactSharedDependencyProxy,
    merge_exact_country_policy_shards,
)


def _option(axis: str, label: str) -> CountryPolicyAxisOption:
    return CountryPolicyAxisOption(axis, f"{axis}:{label}", {}, "fixture", "proven")


def _universe() -> CountryPolicyUniverse:
    return CountryPolicyUniverse(
        "IRE", "1936-01-01", "1936-02-01", "countryctx-fixture", {},
        (
            ("focus", (_option("focus", "a"), _option("focus", "b"))),
            ("research", (_option("research", "a"),)),
            ("law", (_option("law", "a"), _option("law", "b"))),
            ("construction", (_option("construction", "a"),)),
            ("production", (_option("production", "a"),)),
        ),
    )


def _audit(owner: str = "fixture", *, requests: int = 2, evaluations: int = 1) -> ExactSharedDependencyAudit:
    hits = requests - evaluations
    fps = tuple(f"exactfragment-{i:024x}" for i in range(evaluations))
    return ExactSharedDependencyAudit((
        ExactSharedCallOwnerAudit(owner, requests, evaluations, evaluations, hits, fps),
    ), True)


def _candidate(options, equipment: float, civ: float) -> CountryPolicyCandidate:
    pid = AutonomousSimpleCountryPolicyEngine._policy_id(options)
    option_ids = tuple((x.axis, x.option_id) for x in options)
    return CountryPolicyCandidate(
        pid, option_ids, (("civ", civ), ("equipment", equipment)),
        {"plan_id": pid}, f"eval-{pid}", (), {"next_date": "1936-02-02"}, (),
    )


def test_shared_dependency_cache_uses_canonical_serialization_and_preserves_mutation_isolation():
    class FakeShared:
        def __init__(self):
            self.calls = 0

        def compile_country(self, request):
            self.calls += 1
            return {"nested": {"values": [1, 2, 3]}, "request": dict(request)}

    base = FakeShared()
    proxy = _ExactSharedDependencyProxy(base, memoize=True)
    first = proxy.compile_country({"country_tag": "IRE"})
    first["nested"]["values"].append(99)
    second = proxy.compile_country({"country_tag": "IRE"})

    assert second["nested"]["values"] == [1, 2, 3]
    assert base.calls == 1
    audit = proxy.audit()
    assert audit.request_count == 2
    assert audit.evaluation_count == 1
    assert audit.cache_hit_count == 1
    assert ExactSharedDependencyAudit.from_dict(json.loads(json.dumps(audit.to_dict()))) == audit


def test_exact_country_policy_shards_roundtrip_and_merge_complete_cartesian_frontier():
    universe = _universe()
    rows = _recursive_policy_rows(universe)
    candidates = tuple(
        _candidate(row, equipment=float(i), civ=float(3 - i))
        for i, row in enumerate(rows)
    )
    shard_a = CountryPolicyEvaluationShard(universe, 0, 2, candidates[:2], (), _audit("a"))
    shard_b = CountryPolicyEvaluationShard(universe, 2, 4, candidates[2:], (), _audit("b"))

    shard_a = CountryPolicyEvaluationShard.from_dict(json.loads(json.dumps(shard_a.to_dict())))
    shard_b = CountryPolicyEvaluationShard.from_dict(json.loads(json.dumps(shard_b.to_dict())))
    request = SimpleCountryPolicyRequest(
        "IRE", "1936-01-01", "1936-02-01",
        (
            CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
        ),
    )
    result = merge_exact_country_policy_shards(request, (shard_b, shard_a))

    assert result.frontier.universe.fingerprint == universe.fingerprint
    assert result.frontier.completeness_audit["generated_policy_count"] == 4
    assert result.frontier.completeness_audit["evaluated_policy_count"] == 4
    assert result.frontier.completeness_audit["fail_closed_policy_count"] == 0
    assert result.frontier.completeness_audit["complete_within_declared_universe"] is True
    assert result.audit.shard_ranges == ((0, 2), (2, 4))
    assert result.audit.policy_count == 4
    # Every row is a tradeoff in this fixture, so exact Pareto keeps all four.
    assert {x.policy_id for x in result.frontier.frontier} == {x.policy_id for x in candidates}


def test_country_policy_shard_rejects_missing_or_transplanted_policy_even_with_valid_candidate_fingerprint():
    universe = _universe()
    rows = _recursive_policy_rows(universe)
    c0 = _candidate(rows[0], 1.0, 1.0)
    c2 = _candidate(rows[2], 2.0, 1.0)
    with pytest.raises(CountryPolicyFactorizationError, match="exactly cover"):
        CountryPolicyEvaluationShard(universe, 0, 2, (c0, c2), (), _audit())


def test_country_policy_shard_merge_rejects_gaps_and_different_universes():
    universe = _universe()
    rows = _recursive_policy_rows(universe)
    candidates = tuple(_candidate(row, float(i), 1.0) for i, row in enumerate(rows))
    a = CountryPolicyEvaluationShard(universe, 0, 2, candidates[:2], (), _audit("a"))
    b = CountryPolicyEvaluationShard(universe, 2, 4, candidates[2:], (), _audit("b"))
    request = SimpleCountryPolicyRequest(
        "IRE", "1936-01-01", "1936-02-01",
        (CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),),
    )
    with pytest.raises(CountryPolicyFactorizationError, match="complete declared universe"):
        merge_exact_country_policy_shards(request, (a,))

    other = CountryPolicyUniverse(
        universe.country_tag, universe.start_date, universe.end_date,
        "different-countryctx", universe.initial_context, universe.axes,
    )
    other_rows = _recursive_policy_rows(other)
    b_other = CountryPolicyEvaluationShard(
        other, 2, 4,
        tuple(_candidate(row, float(i), 1.0) for i, row in enumerate(other_rows[2:], start=2)),
        (), _audit("other"),
    )
    with pytest.raises(CountryPolicyFactorizationError, match="different exact universes"):
        merge_exact_country_policy_shards(request, (a, b_other))

