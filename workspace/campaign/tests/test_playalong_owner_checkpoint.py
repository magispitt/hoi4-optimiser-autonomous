
from __future__ import annotations

from copy import deepcopy
import pytest

from hoi4_campaign_orchestrator import UnifiedCountryBranchNode
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import (
    PlayalongOwnerCheckpointError,
    PlayalongOwnerState,
    PlayalongReplayCheckpoint,
    exact_replay_from_branch_checkpoint,
)

ADVISOR = "playalongadvisor-a4f88bff55d69208b837c3e8"
FRONTIER = "integratedplayalongsearch-7e9ac2d667c9c22bf8118f20"


def node():
    opts=[]
    for bid in ("industrial_complex","arms_factory","dockyard"):
        oid=f"construction:{bid}:state120"
        opts.append({"axis":"construction","option_id":oid,"payload":{"building_id":bid,"state_id":120,"quantity":1,"infrastructure_level":5},"source":"fixture","legality":"fixture"})
    return UnifiedCountryBranchNode(
        country_tag="ENG",request_fingerprint="countryrequest-fixture",universe_fingerprint="universe-fixture",
        baseline_fingerprint="baseline-fixture",event_date="1936-04-22",decision_date="1936-04-23",decision_kind="construction",
        decision_menu=tuple(x["option_id"] for x in opts),decision_options=tuple(opts),baseline_payload={"fingerprint":"baseline-fixture"},
        strategic_country={"country_tag":"ENG","target_date":"1936-04-23","political_power":100.0},
        strategic_continuation={"next_date":"1936-04-23","political_power":100.0},
        research_continuation={"next_date":"1936-04-23","slots":[{"slot":0,"progress":12.5}]},research_tasks=({"slot":0,"technology_id":"basic_machine_tools"},),
        macro_continuation={"as_of_date":"1936-04-22","construction_progress":{"x":47.0}},
        force_continuation={"next_date":"1936-04-23","free_manpower":1234.0,"units":[{"unit_id":"u1","training_progress":0.25}]},
        sites=({"state_id":120,"infrastructure_level":5},),production={"production_bundle_schema":1,"production_lines":[{"equipment_id":"infantry_equipment_1","factories":9}]},
        focus_history=("ENG_steady_as_she_goes","ENG_home_defence"),declared_research_tasks=(),declared_construction=(),prefix_batches=(),
    )


def checkpoint():
    return PlayalongReplayCheckpoint.from_branch_node(
        node(), source_advisor_fingerprint=ADVISOR, source_frontier_fingerprint=FRONTIER,
        path_prefix=("focus:ENG_steady_as_she_goes",), expected_completed_action_ids=("focus:ENG_home_defence",),
    )


def test_owner_state_from_branch_node_preserves_every_owner_surface():
    n=node(); s=PlayalongOwnerState.from_branch_node(n)
    assert s.checkpoint_date == n.decision_date
    assert s.strategic_continuation["political_power"] == 100.0
    assert s.research_continuation["slots"][0]["progress"] == 12.5
    assert s.macro_continuation["construction_progress"]["x"] == 47.0
    assert s.force_continuation["units"][0]["training_progress"] == 0.25
    assert s.production["production_lines"][0]["factories"] == 9
    assert set(s.owner_hashes) == {"strategic_country","strategic_continuation","research_continuation","research_tasks","macro_continuation","force_continuation","sites","production"}




def test_owner_hash_cache_preserves_fresh_mapping_contract():
    s = PlayalongOwnerState.from_branch_node(node(), include_replan_dependencies=True)
    first = s.owner_hashes
    expected = dict(first)
    first["strategic_country"] = "tampered-caller-copy"
    second = s.owner_hashes
    assert second == expected
    assert second is not first

def test_owner_state_roundtrip_recomputes_identity():
    s=PlayalongOwnerState.from_branch_node(node())
    clone=PlayalongOwnerState.from_mapping(s.to_dict())
    assert clone.fingerprint == s.fingerprint
    assert clone.to_dict() == s.to_dict()


def test_owner_state_tamper_is_detected():
    raw=PlayalongOwnerState.from_branch_node(node()).to_dict()
    raw["force_continuation"]["free_manpower"] += 1
    with pytest.raises(PlayalongOwnerCheckpointError, match="owner-state fingerprint mismatch"):
        PlayalongOwnerState.from_mapping(raw)


def test_checkpoint_roundtrip_binds_advisor_frontier_and_node():
    cp=checkpoint(); clone=PlayalongReplayCheckpoint.from_mapping(cp.to_dict())
    assert clone.fingerprint == cp.fingerprint
    assert clone.source_advisor_fingerprint == ADVISOR
    assert clone.source_frontier_fingerprint == FRONTIER
    assert clone.source_branch_node_fingerprint == node().fingerprint


def test_checkpoint_tamper_is_detected():
    raw=checkpoint().to_dict(); raw["path_prefix"].append("fake")
    with pytest.raises(PlayalongOwnerCheckpointError, match="replay-checkpoint fingerprint mismatch"):
        PlayalongReplayCheckpoint.from_mapping(raw)


def test_choice_outside_menu_fails_closed():
    cp=checkpoint()
    with pytest.raises(PlayalongOwnerCheckpointError, match="outside checkpoint decision menu"):
        cp.validate_choice("construction:synthetic_refinery:state120")


def test_exact_replay_rehydrates_node_and_calls_existing_executor_without_recomputing_owner_state():
    cp=checkpoint(); original=node(); seen={}
    def executor(fresh, choice):
        seen["same_object"] = fresh is original
        seen["node_fp"] = fresh.fingerprint
        seen["choice"] = choice
        seen["training"] = fresh.force_continuation["units"][0]["training_progress"]
        return {"ok":True,"choice":choice,"node":fresh.fingerprint}
    choice="construction:arms_factory:state120"
    out=exact_replay_from_branch_checkpoint(cp,branch_node=original,choice_id=choice,executor=executor)
    assert out["ok"] is True
    assert seen["same_object"] is False
    assert seen["node_fp"] == original.fingerprint
    assert seen["choice"] == choice
    assert seen["training"] == 0.25


def test_exact_replay_rejects_different_branch_node_even_if_choice_is_legal():
    cp=checkpoint(); n=node(); raw=n.to_dict(include_fingerprint=False)
    raw["strategic_country"]["political_power"] = 99.0
    other=UnifiedCountryBranchNode.from_dict(raw)
    with pytest.raises(PlayalongOwnerCheckpointError, match="branch node fingerprint does not match"):
        exact_replay_from_branch_checkpoint(cp,branch_node=other,choice_id="construction:arms_factory:state120",executor=lambda n,c:None)


def test_checkpoint_owner_state_is_deep_copy_not_alias():
    n=node(); raw=n.to_dict(); cp=PlayalongReplayCheckpoint.from_branch_node(raw,source_advisor_fingerprint=ADVISOR,source_frontier_fingerprint=FRONTIER)
    raw["force_continuation"]["units"][0]["training_progress"] = 0.99
    assert cp.owner_state.force_continuation["units"][0]["training_progress"] == 0.25


def test_v02_replan_dependencies_are_opt_in_for_branch_nodes_and_legacy_identity_shape_stays_clean():
    legacy = PlayalongOwnerState.from_branch_node(node())
    assert legacy.exact_replan_dependencies_complete is False
    assert "force_baseline_payload" not in legacy.to_dict()
    assert "current_construction" not in legacy.to_dict()

    replan = PlayalongOwnerState.from_branch_node(node(), include_replan_dependencies=True)
    assert replan.exact_replan_dependencies_complete is True
    assert replan.force_baseline_payload["fingerprint"] == "baseline-fixture"
    assert replan.current_construction == {}
    assert set(replan.owner_hashes) == {
        "strategic_country","strategic_continuation","research_continuation","research_tasks",
        "macro_continuation","force_continuation","sites","production",
        "force_baseline_payload","current_construction",
    }


def test_v02_replan_dependencies_roundtrip_and_tamper_detection():
    s = PlayalongOwnerState.from_branch_node(node(), include_replan_dependencies=True)
    raw = s.to_dict()
    clone = PlayalongOwnerState.from_mapping(raw)
    assert clone.exact_replan_dependencies_complete is True
    assert clone.to_dict() == raw
    raw["force_baseline_payload"]["fingerprint"] = "tampered"
    with pytest.raises(PlayalongOwnerCheckpointError, match="owner-state fingerprint mismatch"):
        PlayalongOwnerState.from_mapping(raw)

