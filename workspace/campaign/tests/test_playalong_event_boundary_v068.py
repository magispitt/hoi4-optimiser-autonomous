
from __future__ import annotations
from copy import deepcopy
import pytest
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import (
    PlayalongOwnerState, PlayalongReplayCheckpoint, exact_replay_from_owner_checkpoint,
    PlayalongOwnerCheckpointError,
)
from hoi4_campaign_orchestrator.playalong_event_boundary import (
    next_explicit_player_boundary, capture_event_boundary,
)

def _components(d="1936-05-30"):
    return dict(
        country_tag="ENG", checkpoint_date=d,
        strategic_country={"country_tag":"ENG","political_power":150.0,"ideas":["volunteer_only"]},
        strategic_continuation={"next_date":d,"political_power":150.0,"active_laws":{"conscription_law":"volunteer_only"}},
        research_continuation={"next_date":d,"researched_technologies":["electronic_mechanical_engineering"]},
        research_tasks=({"slot":0,"technology_id":"mechanical_computing"},),
        macro_continuation={"as_of_date":"1936-05-29","construction_progress":{"c1":10.0}},
        force_continuation={"next_date":d,"free_manpower":10000.0},
        sites=({"state_id":120,"free_shared_slots":3},),
        production={"production_bundle_schema":1,"production_lines":[]},
        focus_history=("ENG_steady_as_she_goes","ENG_home_defence","ENG_prepare_for_the_inevitable"),
        declared_research_tasks=({"slot":0,"technology_id":"mechanical_computing"},),
        declared_construction=({"order_id":"c1","building_id":"arms_factory","state_id":120,"start_date":"1936-04-23"},),
    )

def test_explicit_political_action_becomes_boundary_before_later_owner_completion():
    assert next_explicit_player_boundary("1936-05-01", owner_event_dates=("1936-06-24","1936-07-16"), political_action_dates=("1936-05-30",), manpower_policy_dates=("1936-05-30",)) == "1936-05-30"

def test_owner_boundary_still_wins_if_earlier_than_player_action():
    assert next_explicit_player_boundary("1936-05-01", owner_event_dates=("1936-05-20",), political_action_dates=("1936-05-30",)) == "1936-05-20"

def test_old_action_dates_are_ignored():
    assert next_explicit_player_boundary("1936-05-31", owner_event_dates=("1936-06-24",), political_action_dates=("1936-05-30",)) == "1936-06-24"

def test_generic_owner_state_from_components_roundtrips():
    st=PlayalongOwnerState.from_components(**_components())
    clone=PlayalongOwnerState.from_mapping(st.to_dict())
    assert clone.to_dict()==st.to_dict()
    assert clone.fingerprint==st.fingerprint

def test_generic_law_boundary_roundtrips_and_validates_choice():
    c=_components()
    ev=capture_event_boundary(boundary_id="uk-1936-05-30-conscription", phase="start_of_day_pre_action", event_kinds=("political_action","manpower_policy"), source_advisor_fingerprint="playalongadvisor-a4f88bff55d69208b837c3e8", source_frontier_fingerprint="integratedplayalongsearch-7e9ac2d667c9c22bf8118f20", decision_kind="law", decision_menu=("law:volunteer_only","law:limited_conscription"), path_prefix=("construction:arms_factory:state120",), expected_completed_action_ids=("construction:arms_factory:state120",), **c)
    assert ev.boundary_date=="1936-05-30"
    assert ev.checkpoint.source_branch_node_fingerprint is None
    assert ev.checkpoint.validate_choice("law:limited_conscription")=="law:limited_conscription"
    with pytest.raises(PlayalongOwnerCheckpointError): ev.checkpoint.validate_choice("law:service_by_requirement")
    assert ev.to_dict()["fingerprint"]==ev.fingerprint

def test_generic_owner_replay_rehydrates_and_does_not_alias_checkpoint():
    st=PlayalongOwnerState.from_components(**_components())
    cp=PlayalongReplayCheckpoint.from_owner_state(st, source_advisor_fingerprint="advisor", source_frontier_fingerprint="frontier", decision_kind="law", decision_menu=("law:limited_conscription",))
    seen={}
    def executor(fresh, choice):
        seen["same"] = fresh is st
        raw=fresh.to_dict(); raw["strategic_country"]["political_power"]=0
        return choice, raw["strategic_country"]["political_power"]
    assert exact_replay_from_owner_checkpoint(cp, choice_id="law:limited_conscription", executor=executor)==("law:limited_conscription",0)
    assert seen["same"] is False
    assert cp.owner_state.strategic_country["political_power"]==150.0

def test_tampered_nested_owner_state_is_rejected():
    st=PlayalongOwnerState.from_components(**_components())
    cp=PlayalongReplayCheckpoint.from_owner_state(st, source_advisor_fingerprint="advisor", source_frontier_fingerprint="frontier", decision_kind="law", decision_menu=("law:limited_conscription",))
    raw=deepcopy(cp.to_dict()); raw["owner_state"]["force_continuation"]["free_manpower"] += 1
    with pytest.raises(PlayalongOwnerCheckpointError): PlayalongReplayCheckpoint.from_mapping(raw)

def test_checkpoint_date_anchor_is_enforced():
    c=_components(); c["force_continuation"]={"next_date":"1936-05-31"}
    with pytest.raises(PlayalongOwnerCheckpointError): PlayalongOwnerState.from_components(**c)

def test_unbound_capture_can_be_created_during_search_then_bound_after_result_identity_exists():
    from hoi4_campaign_orchestrator.playalong_event_boundary import capture_owner_boundary
    c=_components()
    raw=capture_owner_boundary(
        boundary_id="may30", phase="start_of_day_pre_action", event_kinds=("political_action",),
        decision_kind="law", decision_menu=("law:volunteer_only","law:limited_conscription"), **c,
    )
    assert raw.status.startswith("UNBOUND_EXACT_OWNER_BOUNDARY")
    bound=raw.bind(source_advisor_fingerprint="advisor-final",source_frontier_fingerprint="frontier-final")
    assert bound.checkpoint.source_advisor_fingerprint=="advisor-final"
    assert bound.checkpoint.source_frontier_fingerprint=="frontier-final"
    assert bound.checkpoint.owner_state.fingerprint==raw.owner_state.fingerprint


def test_v03_generic_boundary_captures_exact_replan_dependencies():
    from hoi4_campaign_orchestrator.playalong_event_boundary import capture_owner_boundary
    c = _components()
    c["force_baseline_payload"] = {"fingerprint":"forcebaseline-fixture","population":47000000}
    c["current_construction"] = {"order_id":"c1","building_id":"arms_factory","state_id":120}
    cap = capture_owner_boundary(
        boundary_id="may30-replan", phase="start_of_day_pre_action", event_kinds=("political_action",),
        decision_kind="law", decision_menu=("law:limited_conscription",), **c,
    )
    assert cap.owner_state.exact_replan_dependencies_complete is True
    assert cap.owner_state.force_baseline_payload["population"] == 47000000
    assert cap.owner_state.current_construction["order_id"] == "c1"
    clone = PlayalongOwnerState.from_mapping(cap.owner_state.to_dict())
    assert clone.fingerprint == cap.owner_state.fingerprint

