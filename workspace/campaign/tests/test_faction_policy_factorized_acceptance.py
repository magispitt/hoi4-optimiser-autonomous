

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    ExactFactionPolicySearchEngine,
    ExactFactorizedFactionPolicySearchEngine,
    FactorizedFactionPolicyResult,
    FactionPolicyRequest,
)
from hoi4_shared_context import ResearchTimelineOracle, StartingRelationshipCompiler, TechnologyCatalog

from test_faction_policy_acceptance import _base, _country_states


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
VALIDATION = Path(__file__).resolve().parents[1] / "reference" / "FACTION_POLICY_FACTORIZATION_V04_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run source-backed faction factorization v0.4 acceptance",
)


def _inputs():
    compact = ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt"
    source = ROOT / "HOI4 basic information.zip"
    states = _country_states()
    relationship_compiler = StartingRelationshipCompiler(source, compact)
    relationship = relationship_compiler.compile(
        ("ENG", "CAN"),
        enabled_dlcs=("Together for Victory",),
        technology_sharing_group_ids=("commonwealth_research",),
    )
    formula = relationship_compiler.technology_sharing_formula("commonwealth_research")
    catalog = TechnologyCatalog.from_file(compact)
    return states, relationship, formula, catalog


def _prove(states, relationship, formula, catalog, *, reverse: bool = False):
    reference = ExactFactionPolicySearchEngine(ResearchTimelineOracle(catalog))
    engine = ExactFactorizedFactionPolicySearchEngine(reference)
    return engine.prove(
        FactionPolicyRequest(),
        base_faction=_base(states, reverse=reverse),
        relationship_snapshot=relationship,
        formula=formula,
    )


def test_eng_can_source_backed_factorized_search_exactly_matches_full_cartesian():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))
    states, relationship, formula, catalog = _inputs()
    result = _prove(states, relationship, formula, catalog)
    reverse = _prove(states, relationship, formula, catalog, reverse=True)
    resumed = FactorizedFactionPolicyResult.from_dict(json.loads(json.dumps(result.to_dict())))

    assert result.to_dict() == reverse.to_dict() == resumed.to_dict()
    assert result.frontier.fingerprint == expected["unchanged_v03_frontier_fingerprint"]
    assert result.proof.fingerprint == expected["factorization_proof_fingerprint"]
    assert result.fingerprint == expected["factorized_result_fingerprint"]
    assert result.proof.reference_candidate_fingerprints == result.proof.factorized_candidate_fingerprints
    assert result.proof.reference_frontier_policy_ids == result.proof.factorized_frontier_policy_ids
    assert result.proof.serialized_frontier_sha256 == expected["serialized_frontier_sha256"]

    audit = result.proof.exact_factorization_audit
    assert audit.fingerprint == expected["exact_factorization_audit_fingerprint"]
    assert audit.joint_policy_count == expected["policy_count"] == 4
    assert audit.fragment_request_count == expected["fragment_request_count"] == 8
    assert audit.unique_fragment_count == expected["unique_fragment_count"] == 4
    assert audit.fragment_cache_hits == expected["fragment_cache_hits"] == 4
    assert result.proof.reference_research_simulation_count == expected["reference_research_simulations"] == 12
    assert result.proof.factorized_research_simulation_count == expected["factorized_research_simulations"] == 6
    assert result.proof.reference_sharing_evaluation_count == expected["reference_sharing_evaluations"] == 4
    assert result.proof.factorized_sharing_evaluation_count == expected["factorized_sharing_evaluations"] == 2
    assert result.proof.research_simulation_reduction_fraction == expected["research_simulation_reduction_fraction"] == 0.5
    assert result.proof.sharing_evaluation_reduction_fraction == expected["sharing_evaluation_reduction_fraction"] == 0.5

