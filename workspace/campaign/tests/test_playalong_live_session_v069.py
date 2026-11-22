
from __future__ import annotations

from copy import deepcopy
import pytest

from hoi4_campaign_orchestrator.playalong_live_session import (
    PlayalongLiveSession, PlayalongLiveSessionError, LiveReplayOutcome, LiveReplanBundle,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState, PlayalongReplayCheckpoint

ADVISOR_FP = "playalongadvisor-a4f88bff55d69208b837c3e8"
FRONTIER_FP = "integratedplayalongsearch-7e9ac2d667c9c22bf8118f20"
SELECTED = "construction:arms_factory:state120|law:limited_conscription|production:infantry_equipment_1"


def candidate(first, law, prod, deployed, last, training=0.4857629905755751):
    path = f"{first}|{law}|{prod or 'production:auto'}"
    dates = {"construction_1":"1936-04-23","law":"1936-05-30"}
    if ":arms_factory:" in first:
        dates["production"]="1936-07-16"; dates["construction_2"]="1936-07-16"
    elif ":dockyard:" in first: dates["construction_2"]="1936-06-18"
    else: dates["construction_2"]="1936-08-26"
    return {
        "path_id":path,"first_construction_choice_id":first,"law_choice_id":law,"production_choice_id":prod,
        "second_construction_choice_id":"construction:industrial_complex:state121","decision_dates":dates,
        "fieldable_metrics":{
            "deployed_forces":deployed,"last_deployment_date":last,"queued_forces":13 if deployed==11 else 23,
            "limiting_dimensions":["training"] if deployed==11 else ["manpower"],
            "next_unit_training_fill":training,"next_unit_equipment_fill":1.0,
            "next_unit_manpower_fill":1.0 if deployed==11 else 0.3090237709266815,
            "final_free_manpower":110924.3803348275 if deployed==11 else 0.0,
        },
    }


def frontier():
    arms="construction:arms_factory:state120"; civ="construction:industrial_complex:state120"; dock="construction:dockyard:state120"
    limited="law:limited_conscription"; volunteer="law:volunteer_only"; rows=[]
    for prod in ("production:artillery_equipment_1","production:infantry_equipment_1","production:support_equipment_1"):
        rows.append(candidate(arms,limited,prod,11,"1936-08-27" if prod.endswith("infantry_equipment_1") else "1936-08-29",0.6388838018331003 if prod.endswith("infantry_equipment_1") else 0.4857629905755751))
        rows.append(candidate(arms,volunteer,prod,1,"1936-04-08",0.9507869924373534))
    rows += [candidate(civ,limited,None,11,"1936-08-29"), candidate(civ,volunteer,None,1,"1936-04-08",0.95), candidate(dock,limited,None,11,"1936-08-29"), candidate(dock,volunteer,None,1,"1936-04-08",0.95)]
    return {"fingerprint":FRONTIER_FP,"candidates":rows}


def advisor():
    return {
        "fingerprint":ADVISOR_FP,"country_tag":"ENG","source_frontier_fingerprint":FRONTIER_FP,
        "selected_path_id":SELECTED,"validated_through":"1936-09-01",
        "actions":[
            {"date":"1936-05-30","category":"law","action_id":"law:limited_conscription","instruction":"Change to Limited Conscription."},
            {"date":"1936-06-02","category":"research","action_id":"research:refill:1936-06-02","instruction":"Refill research."},
            {"date":"1936-07-16","category":"construction","action_id":"construction:industrial_complex:state121","instruction":"Start CIV."},
            {"date":"1936-07-16","category":"production","action_id":"production:infantry_equipment_1","instruction":"Assign new MIL."},
        ],
    }


def components(d="1936-05-30", pp=150.0):
    prev="1936-05-29" if d=="1936-05-30" else "1936-05-30"
    return dict(
        country_tag="ENG", checkpoint_date=d,
        strategic_country={"country_tag":"ENG","political_power":pp,"ideas":["volunteer_only"]},
        strategic_continuation={"next_date":d,"political_power":pp,"active_laws":{"conscription_law":"volunteer_only"}},
        research_continuation={"next_date":d,"researched_technologies":["electronic_mechanical_engineering"]},
        research_tasks=({"slot":0,"technology_id":"mechanical_computing"},),
        macro_continuation={"as_of_date":prev,"construction_progress":{"c1":10.0}},
        force_continuation={"next_date":d,"free_manpower":10000.0},
        sites=({"state_id":120,"free_shared_slots":3},), production={"production_bundle_schema":1,"production_lines":[]},
        focus_history=("ENG_steady_as_she_goes","ENG_home_defence","ENG_prepare_for_the_inevitable"),
        declared_research_tasks=({"slot":0,"technology_id":"mechanical_computing"},),
        declared_construction=({"order_id":"c1","building_id":"arms_factory","state_id":120,"start_date":"1936-04-23"},),
    )


def may30_checkpoint():
    st=PlayalongOwnerState.from_components(**components())
    return PlayalongReplayCheckpoint.from_owner_state(
        st, source_advisor_fingerprint=ADVISOR_FP, source_frontier_fingerprint=FRONTIER_FP,
        decision_kind="law", decision_menu=("law:volunteer_only","law:limited_conscription"),
        path_prefix=("construction:arms_factory:state120",),
        expected_completed_action_ids=("construction:arms_factory:state120",),
    )


def observed(d, **kw):
    x={"country_tag":"ENG","date":d,"source_advisor_fingerprint":ADVISOR_FP}
    x.update(kw); return x


def test_on_time_may30_surfaces_law_without_replay():
    s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(may30_checkpoint(),))
    out=s.report(observed("1936-05-30",first_construction_choice_id="construction:arms_factory:state120"))
    assert out.replay_performed is False
    assert out.confidence=="EXACT_WITHIN_FROZEN_INTEGRATED_FRONTIER"
    assert any(x.action_id=="law:limited_conscription" for x in out.due_now)
    assert any(x.action_id=="production:infantry_equipment_1" for x in out.upcoming)


def test_on_time_already_clicked_does_not_repeat_law():
    s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(may30_checkpoint(),))
    out=s.report(observed("1936-05-30",first_construction_choice_id="construction:arms_factory:state120",law_choice_id="law:limited_conscription",completed_action_ids=["law:limited_conscription"]))
    assert all(x.action_id!="law:limited_conscription" for x in out.due_now)


def test_may31_missing_law_without_replay_handler_suppresses_stale_future():
    cp=may30_checkpoint(); s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(cp,))
    out=s.report(observed("1936-05-31",first_construction_choice_id="construction:arms_factory:state120"))
    assert out.replay_performed is False
    assert out.replay_checkpoint_fingerprint==cp.fingerprint
    assert out.future_instructions_suppressed is True
    assert out.upcoming==()


def test_may31_exact_owner_replay_can_show_current_decision_but_not_stale_july_plan():
    cp=may30_checkpoint(); s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(cp,))
    calls=[]
    def replay_handler(got, obs):
        calls.append(got.fingerprint)
        st=PlayalongOwnerState.from_components(**components("1936-05-31",151.0))
        return LiveReplayOutcome("1936-05-31",st,"law",("law:volunteer_only","law:limited_conscription"),"law:limited_conscription","Fieldability search still prefers Limited Conscription.")
    out=s.report(observed("1936-05-31",first_construction_choice_id="construction:arms_factory:state120"),replay_handler=replay_handler)
    assert calls==[cp.fingerprint]
    assert out.replay_performed is True and out.reoptimisation_performed is False
    assert out.future_instructions_suppressed is True
    assert [x.action_id for x in out.due_now]==["law:limited_conscription"]
    assert out.upcoming==()


def test_fresh_reoptimizer_unlocks_future_instructions_and_atomically_rebinds_plan():
    cp=may30_checkpoint(); s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(cp,))
    st31=PlayalongOwnerState.from_components(**components("1936-05-31",151.0))
    def replay_handler(got, obs):
        return LiveReplayOutcome("1936-05-31",st31,"law",("law:volunteer_only","law:limited_conscription"),"law:limited_conscription")
    NEW_F="freshfrontier-may31"; NEW_A="freshadvisor-may31"
    def reopt(replay, obs):
        f={"fingerprint":NEW_F,"candidates":[]}
        a={"fingerprint":NEW_A,"country_tag":"ENG","source_frontier_fingerprint":NEW_F,"selected_path_id":"fresh-path","validated_through":"1936-09-01","actions":[{"date":"1936-06-03","category":"research","action_id":"research:fresh","instruction":"Fresh research instruction."}]}
        return LiveReplanBundle(a,f,(),"EXACT_FRESH_SUFFIX_SEARCH")
    out=s.report(observed("1936-05-31",first_construction_choice_id="construction:arms_factory:state120"),replay_handler=replay_handler,reoptimizer=reopt)
    assert out.replay_performed and out.reoptimisation_performed
    assert out.future_instructions_suppressed is False
    assert out.source_advisor_fingerprint==NEW_A and out.source_frontier_fingerprint==NEW_F
    assert [x.action_id for x in out.upcoming]==["research:fresh"]
    assert s.advisor["fingerprint"]==NEW_A and s.frontier["fingerprint"]==NEW_F


def test_reoptimizer_provenance_mismatch_fails_before_mutating_session():
    cp=may30_checkpoint(); s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(cp,))
    st31=PlayalongOwnerState.from_components(**components("1936-05-31",151.0))
    def replay_handler(got, obs): return LiveReplayOutcome("1936-05-31",st31,"law",("law:limited_conscription",),"law:limited_conscription")
    def bad(replay, obs): return LiveReplanBundle({"fingerprint":"a","source_frontier_fingerprint":"x"},{"fingerprint":"f"})
    olda=s.advisor["fingerprint"]
    with pytest.raises(PlayalongLiveSessionError):
        s.report(observed("1936-05-31",first_construction_choice_id="construction:arms_factory:state120"),replay_handler=replay_handler,reoptimizer=bad)
    assert s.advisor["fingerprint"]==olda


def test_represented_civ_branch_reoptimises_without_owner_replay():
    s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(may30_checkpoint(),))
    out=s.report(observed("1936-05-01",first_construction_choice_id="construction:industrial_complex:state120"))
    assert out.classification=="REPRESENTED_BRANCH_REOPTIMISATION"
    assert out.replay_performed is False
    assert out.recommended_path_id=="construction:industrial_complex:state120|law:limited_conscription|production:auto"


def test_checkpoint_wrong_plan_is_rejected_at_session_creation():
    cp=may30_checkpoint(); raw=deepcopy(cp.to_dict()); raw.pop("fingerprint",None); raw["source_frontier_fingerprint"]="other"
    bad=PlayalongReplayCheckpoint.from_mapping(raw)
    with pytest.raises(PlayalongLiveSessionError):
        PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(bad,))


def test_sequential_reports_increment_session_index_without_mutating_checkpoint():
    cp=may30_checkpoint(); before=cp.to_dict(); s=PlayalongLiveSession(session_id="uk-live",advisor=advisor(),frontier=frontier(),owner_checkpoints=(cp,))
    a=s.report(observed("1936-05-01",first_construction_choice_id="construction:arms_factory:state120"))
    b=s.report(observed("1936-05-30",first_construction_choice_id="construction:arms_factory:state120"))
    assert (a.report_index,b.report_index)==(1,2)
    assert cp.to_dict()==before

