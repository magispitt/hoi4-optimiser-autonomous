

from __future__ import annotations

import json

from hoi4_campaign_orchestrator import (
    ExactFactorizedFactionPolicySearchEngine,
    FactorizedFactionPolicyResult,
    FactionPolicyRequest,
)

from test_faction_policy import _engine, _search
from test_faction_research_sharing import _faction, _formula, _relationship


def _prove(*, reverse: bool = False):
    reference = _engine()
    engine = ExactFactorizedFactionPolicySearchEngine(reference)
    return engine.prove(
        FactionPolicyRequest(),
        base_faction=_faction(reverse=reverse),
        relationship_snapshot=_relationship(),
        formula=_formula(),
    )


def test_factorized_search_is_exactly_identical_to_full_cartesian_v03_frontier():
    reference = _search()
    result = _prove()
    assert result.frontier.to_dict() == reference.to_dict()
    assert result.frontier.fingerprint == reference.fingerprint
    assert result.proof.reference_frontier_fingerprint == reference.fingerprint
    assert result.proof.factorized_frontier_fingerprint == reference.fingerprint
    assert result.proof.reference_candidate_fingerprints == result.proof.factorized_candidate_fingerprints
    assert result.proof.reference_frontier_policy_ids == result.proof.factorized_frontier_policy_ids


def test_factorization_reuses_only_exact_member_dependency_fragments():
    proof = _prove().proof
    audit = proof.exact_factorization_audit
    assert audit.joint_policy_count == 4
    assert audit.fragment_request_count == 8
    assert audit.unique_fragment_count == 4
    assert audit.fragment_cache_hits == 4
    assert proof.reference_research_simulation_count == 12
    assert proof.factorized_research_simulation_count == 6
    assert proof.reference_sharing_evaluation_count == 4
    assert proof.factorized_sharing_evaluation_count == 2
    assert proof.research_simulation_reduction_fraction == 0.5
    assert proof.sharing_evaluation_reduction_fraction == 0.5


def test_factorized_engine_does_not_use_per_joint_reference_evaluator():
    reference = _engine()
    reference._evaluate = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("full evaluator called"))
    result = ExactFactorizedFactionPolicySearchEngine(reference).search(
        FactionPolicyRequest(),
        base_faction=_faction(),
        relationship_snapshot=_relationship(),
        formula=_formula(),
    )
    assert result.fingerprint == _search().fingerprint


def test_factorization_result_round_trip_and_member_order_invariance():
    forward = _prove()
    reverse = _prove(reverse=True)
    resumed = FactorizedFactionPolicyResult.from_dict(json.loads(json.dumps(forward.to_dict())))
    assert resumed.to_dict() == forward.to_dict() == reverse.to_dict()
    assert resumed.fingerprint == forward.fingerprint == reverse.fingerprint

