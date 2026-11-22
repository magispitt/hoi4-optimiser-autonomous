

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from hoi4_campaign_orchestrator import (
    ExactFactionPolicySearchEngine,
    FactionPolicyCheckpoint,
    FactionPolicyError,
    FactionPolicyFrontier,
    FactionPolicyRequest,
    independently_enumerate_faction_policy_options,
)
from hoi4_shared_context import ResearchTimelineOracle, TechnologyCatalog

from test_faction_research_sharing import _faction, _formula, _relationship


def _catalog(*, source_hash: str | None = None, fixture: bool = True) -> TechnologyCatalog:
    provenance = {"target_game_version": "1.19.2"}
    if source_hash is not None:
        provenance["source_set_sha256"] = source_hash
    compact = {
        "provenance": provenance,
        "defines": {"NTechnology": {
            "BASE_TECH_COST": 110, "BASE_RESEARCH_POINTS_SAVED": 30,
            "BASE_YEAR_AHEAD_PENALTY_FACTOR": 2, "MIN_RESEARCH_SPEED": 0.1,
        }},
        "records": {"technology": [
            {
                "id": "basic_fortification_tech",
                "source": "common/technologies/electronic_mechanical_engineering.txt",
                "data": {"research_cost": 1.5, "start_year": 1936, "categories": ["cat_fortification"]},
            },
            {
                "id": "basic_machine_tools",
                "source": "common/technologies/industry.txt",
                "data": {"research_cost": 1.5, "start_year": 1936, "categories": ["cat_production", "industry"]},
            },
            {
                "id": "electronic_mechanical_engineering",
                "source": "common/technologies/electronic_mechanical_engineering.txt",
                "data": {"research_cost": 1.0, "start_year": 1936, "categories": ["electronics"]},
            },
        ]},
    }
    return TechnologyCatalog(compact, test_fixture_id="faction-policy-v03" if fixture else None)


def _engine(catalog: TechnologyCatalog | None = None, *, allow_fixture: bool = True):
    return ExactFactionPolicySearchEngine(
        ResearchTimelineOracle(catalog or _catalog()),
        allow_test_fixture_catalog=allow_fixture,
    )


def _search(engine=None, base=None, relationship=None, formula=None):
    return (engine or _engine()).search(
        FactionPolicyRequest(), base_faction=base or _faction(),
        relationship_snapshot=relationship or _relationship(), formula=formula or _formula(),
    )


def _hash(prefix: str, value) -> str:
    return prefix + "-" + sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()[:24]


def _refresh_candidate_identity(raw: dict) -> None:
    raw["policy_id"] = _hash("factionpolicy", raw["option_ids"])
    raw["member_research_fingerprints"] = {
        tag: result["fingerprint"] for tag, result in raw["member_results"].items()
    }
    identity = {
        "policy_id": raw["policy_id"],
        "option_ids": raw["option_ids"],
        "metrics": raw["metrics"],
        "member_future_state_fingerprints": raw["member_future_state_fingerprints"],
        "member_research_fingerprints": raw["member_research_fingerprints"],
        "sharing_evaluation": raw["sharing_evaluation"],
        "base_faction_fingerprint": raw["base_faction_fingerprint"],
        "relationship_fingerprint": raw["relationship_fingerprint"],
        "formula_fingerprint": raw["formula_fingerprint"],
        "catalog_fingerprint": raw["catalog_fingerprint"],
    }
    raw["fingerprint"] = _hash("factionpolicycandidate", identity)


def _refresh_frontier_identity(raw: dict) -> None:
    candidates = sorted((*raw["frontier"], *raw["archive"]), key=lambda row: row["policy_id"])
    raw["candidate_fingerprints"] = [row["fingerprint"] for row in candidates]
    identity = {
        "schema": raw["schema"], "version": raw["version"], "status": raw["status"],
        "boundary": raw["boundary"], "universe_fingerprint": raw["universe_fingerprint"],
        "candidate_fingerprints": raw["candidate_fingerprints"],
        "frontier_policy_ids": raw["frontier_policy_ids"],
        "production_enumerator_sha256": raw["production_enumerator_sha256"],
        "independent_enumerator_sha256": raw["independent_enumerator_sha256"],
        "evaluated_policy_count": raw["evaluated_policy_count"],
    }
    raw["fingerprint"] = _hash("factionpolicyfrontier", identity)


def test_generated_two_by_two_universe_and_exact_candidate_metrics():
    result = _search()
    axes = {tag: [row.technology_id for row in options] for tag, options in result.universe.axes}
    assert axes == {
        "CAN": ["basic_fortification_tech", "electronic_mechanical_engineering"],
        "ENG": ["basic_fortification_tech", "basic_machine_tools"],
    }
    assert len(result.universe.production_option_tuples) == 4
    assert result.universe.production_option_tuples == result.universe.independent_option_tuples
    assert result.universe.independent_option_tuples == independently_enumerate_faction_policy_options(result.universe.axes)
    assert len(result.candidates) == 4
    assert len({row.policy_id for row in result.candidates}) == 4

    metrics = {
        (dict(row.option_ids)["CAN"], dict(row.option_ids)["ENG"]): row.metric_map
        for row in result.candidates
    }
    assert metrics == {
        ("research:CAN:slot0:basic_fortification_tech", "research:ENG:slot0:basic_fortification_tech"):
            {"CAN_one_day_progress": 1.0, "ENG_one_day_progress": 1.0},
        ("research:CAN:slot0:basic_fortification_tech", "research:ENG:slot0:basic_machine_tools"):
            {"CAN_one_day_progress": 1.0, "ENG_one_day_progress": 1.0},
        ("research:CAN:slot0:electronic_mechanical_engineering", "research:ENG:slot0:basic_fortification_tech"):
            {"CAN_one_day_progress": 1.1, "ENG_one_day_progress": 1.0},
        ("research:CAN:slot0:electronic_mechanical_engineering", "research:ENG:slot0:basic_machine_tools"):
            {"CAN_one_day_progress": 1.1, "ENG_one_day_progress": 1.0},
    }
    for row in result.candidates:
        can = dict(row.option_ids)["CAN"]
        sharing = row.sharing_evaluation
        if can.endswith("electronic_mechanical_engineering"):
            assert sharing["provider_state"] == "PROVEN_POSITIVE"
            assert sharing["qualifying_member_tags"] == ["ENG"]
            assert sharing["applied_bonus"] == 0.1
        else:
            assert sharing["provider_state"] == "PROVEN_ZERO"
            assert sharing["qualifying_member_tags"] == []
            assert sharing["applied_bonus"] == 0.0
        assert row.research_results["ENG"]["continuation_state"]["active_tasks"]["0"]["research_speed_factor_addition"] == 0.0


def test_exact_pareto_matches_independent_reference_without_tie_merging():
    result = _search()
    rows = result.candidates

    def dominates(a, b):
        av = a.metric_map; bv = b.metric_map
        return all(av[key] >= bv[key] for key in av) and any(av[key] > bv[key] for key in av)

    reference = tuple(sorted(
        (row for row in rows if not any(other.policy_id != row.policy_id and dominates(other, row) for other in rows)),
        key=lambda row: row.policy_id,
    ))
    assert result.frontier == reference
    assert len(result.frontier) == 2
    assert all(dict(row.option_ids)["CAN"].endswith("electronic_mechanical_engineering") for row in result.frontier)
    assert len({row.metric_map["ENG_one_day_progress"] for row in result.frontier}) == 1
    assert len({row.policy_id for row in result.frontier}) == 2


def test_halfway_checkpoint_round_trip_resume_and_member_order_invariance():
    engine = _engine(); request = FactionPolicyRequest()
    base = _faction()
    full = engine.search(request, base_faction=base, relationship_snapshot=_relationship(), formula=_formula())
    checkpoint = engine.checkpoint(
        request, after=2, base_faction=base,
        relationship_snapshot=_relationship(), formula=_formula(),
    )
    resumed_checkpoint = FactionPolicyCheckpoint.from_dict(json.loads(json.dumps(checkpoint.to_dict())))
    resumed = engine.resume(
        resumed_checkpoint, base_faction=base,
        relationship_snapshot=_relationship(), formula=_formula(),
    )
    reversed_result = engine.search(
        request, base_faction=_faction(reverse=True),
        relationship_snapshot=_relationship(), formula=_formula(),
    )
    round_trip = FactionPolicyFrontier.from_dict(json.loads(json.dumps(full.to_dict())))
    assert resumed.to_dict() == full.to_dict() == reversed_result.to_dict() == round_trip.to_dict()
    assert resumed.fingerprint == full.fingerprint == reversed_result.fingerprint == round_trip.fingerprint



def test_serialized_nested_research_contents_cannot_hide_behind_claimed_fingerprint():
    raw = deepcopy(_search().to_dict())
    target = raw["frontier"][0]
    target["member_results"]["CAN"]["continuation_state"]["active_tasks"]["0"]["progress"] += 0.25
    # Deliberately retain the original nested timeline fingerprint and every outer
    # claimed fingerprint.  Older deserialization trusted those claims.
    with pytest.raises(FactionPolicyError, match="Research fingerprint does not match its contents"):
        FactionPolicyFrontier.from_dict(raw)


def test_serialized_reported_metric_is_rederived_even_with_self_consistent_outer_fingerprints():
    raw = deepcopy(_search().to_dict())
    target = raw["frontier"][0]
    target["metrics"]["CAN_one_day_progress"] += 7.0
    _refresh_candidate_identity(target)
    _refresh_frontier_identity(raw)
    with pytest.raises(FactionPolicyError, match="reported metric does not match Research result"):
        FactionPolicyFrontier.from_dict(raw)


def test_serialized_candidate_provenance_is_bound_to_exact_universe_even_when_rehashed():
    raw = deepcopy(_search().to_dict())
    target = raw["frontier"][0]
    target["base_faction_fingerprint"] = "factionstate-adversarial-transplant"
    _refresh_candidate_identity(target)
    _refresh_frontier_identity(raw)
    with pytest.raises(FactionPolicyError, match="candidate provenance does not match its universe"):
        FactionPolicyFrontier.from_dict(raw)


def test_serialized_counterfactual_delta_is_rederived_from_rehashed_research_contents():
    raw = deepcopy(_search().to_dict())
    target = raw["frontier"][0]
    counterfactual = target["sharing_evaluation"]["no_sharing_result"]
    counterfactual["continuation_state"]["active_tasks"]["0"]["progress"] += 0.2
    payload = dict(counterfactual); payload.pop("fingerprint")
    counterfactual["fingerprint"] = _hash("timeline", payload)
    # The candidate identity contains the complete sharing payload, so make every
    # outer claim self-consistent too.  The stale causal delta must still fail.
    _refresh_candidate_identity(target)
    _refresh_frontier_identity(raw)
    with pytest.raises(FactionPolicyError, match="causal Research delta does not match result contents"):
        FactionPolicyFrontier.from_dict(raw)

def test_missing_or_mismatched_provenance_never_becomes_zero_sharing():
    with pytest.raises(FactionPolicyError, match="eligibility is unproven"):
        _search(relationship=_relationship(can_membership=False))

    mismatched_formula = replace(_formula(), common_source_set_sha256="e" * 64)
    with pytest.raises(FactionPolicyError, match="provenance does not match"):
        _search(formula=mismatched_formula)

    mismatched_catalog = _catalog(source_hash="e" * 64, fixture=False)
    with pytest.raises(FactionPolicyError, match="source provenance does not match"):
        _search(engine=_engine(mismatched_catalog, allow_fixture=False))

    with pytest.raises(FactionPolicyError, match="recipient is absent"):
        _engine().generate_universe(
            replace(FactionPolicyRequest(), sharing_recipient_tag="IRE"),
            base_faction=_faction(), relationship_snapshot=_relationship(), formula=_formula(),
        )

    engine = _engine()
    checkpoint = engine.checkpoint(
        FactionPolicyRequest(), after=2, base_faction=_faction(),
        relationship_snapshot=_relationship(), formula=_formula(),
    )
    with pytest.raises(FactionPolicyError, match="checkpoint universe does not match"):
        engine.resume(
            checkpoint, base_faction=_faction(can_techs=("unrelated_owned_technology",)),
            relationship_snapshot=_relationship(), formula=_formula(),
        )

