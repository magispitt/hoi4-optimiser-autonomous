
from __future__ import annotations
import json
from pathlib import Path
from hoi4_campaign_orchestrator.uk_early_live_alpha import build_fresh_uk_early_advisor
from hoi4_campaign_orchestrator.playalong_live_session import LiveReplanBundle

ROOT=Path(__file__).resolve().parents[1]/'reference'
FRONTIER=ROOT/'V069_MAY31_FRESH_INTEGRATED_FRONTIER.json'
ADVISOR=ROOT/'V069_MAY31_FRESH_PLAYALONG_ADVISOR.json'

def _f(): return json.loads(FRONTIER.read_text())
def _a(): return json.loads(ADVISOR.read_text())

def test_fresh_may31_frontier_is_complete_and_keeps_winner():
    f=_f()
    assert f['fingerprint']=='integratedplayalongsearch-b965328a907e7d219b784a6f'
    assert len(f['candidates'])==10 and len(f['pareto_frontier'])==6
    assert f['recommended_for_fieldable_force']=='construction:arms_factory:state120|law:limited_conscription|production:infantry_equipment_1'
    assert f['law_context']['action_date']=='1936-05-31'
    assert f['law_context']['action_day_pp_before']==151.0
    assert f['law_context']['action_day_pp_after']==1.0
    assert f['law_context']['manpower_policy']['date']=='1936-05-31'

def test_may31_fresh_winner_recertifies_later_dates_and_checkpoint():
    f=_f(); w=next(x for x in f['candidates'] if x['path_id']==f['recommended_for_fieldable_force'])
    assert w['decision_dates']=={'construction_1':'1936-04-23','law':'1936-05-31','production':'1936-07-16','construction_2':'1936-07-16'}
    assert w['fieldable_metrics']['deployed_forces']==11
    assert w['fieldable_metrics']['last_deployment_date']=='1936-08-27'
    assert w['fieldable_metrics']['queued_forces']==13
    assert w['leaf']['metrics']['civ']==33.0
    assert w['leaf']['metrics']['pp']==95.0

def test_fresh_advisor_is_derived_from_fresh_frontier_and_has_14_actions():
    f=_f(); generated=build_fresh_uk_early_advisor(f); frozen=_a()
    assert generated==frozen
    assert generated['fingerprint']=='livealphaadvisor-8808353de1dc3a787af84a8c'
    assert generated['source_frontier_fingerprint']==f['fingerprint']
    assert len(generated['actions'])==14
    law=[x for x in generated['actions'] if x['category']=='law']
    assert len(law)==1 and law[0]['date']=='1936-05-31'
    july=[x for x in generated['actions'] if x['date']=='1936-07-16']
    assert {x['category'] for x in july}=={'construction','production'}

def test_fresh_replan_bundle_provenance_is_accepted():
    b=LiveReplanBundle(advisor=_a(),frontier=_f())
    assert b.search_status=='FRESH_INTEGRATED_REOPTIMISATION'
